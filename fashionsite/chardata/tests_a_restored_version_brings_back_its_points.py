# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Restoring a saved solution brings back the characteristic points and scrolls it was solved with."""

import json
import pickle

from django.test import TestCase

from chardata.models import Char, CharBaseStats
from chardata.solution_history import record_solution_generation
from chardata import tests as history_tests
from chardata.util import get_stats_and_scrolled
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.modelresult import ModelResultMinimal

SOLVED_POINTS = {'vit': 325, 'wis': 0, 'str': 300, 'int': 0, 'cha': 0, 'agi': 370}
SOLVED_SCROLLS = {'Vitality': 100, 'Wisdom': 100, 'Strength': 100,
                  'Intelligence': 100, 'Chance': 50, 'Agility': 100}
LATER_POINTS = {'vit': 0, 'wis': 0, 'str': 0, 'int': 995, 'cha': 0, 'agi': 0}
LATER_SCROLLS = {'vit': 100, 'wis': 100, 'str': 100, 'int': 100, 'cha': 100, 'agi': 100}
UNTOUCHED_FIELDS = ('options', 'stats_weight', 'minimum_stats', 'minimum_crits',
                    'inclusions', 'exclusions', 'allow_points_distribution',
                    'level', 'char_class', 'link_shared')


class ARestoredVersionBringsBackItsPointsTests(TestCase):

    _build_char_with_items = history_tests.SolutionGenerationHistoryTests._build_char_with_items
    _base_input = staticmethod(history_tests.SolutionGenerationHistoryTests._base_input)

    def _input(self, scrolls):
        base = self._base_input()
        base['base_stats_by_attr'] = dict(scrolls)
        return base

    def _write_points(self, char, points, scrolls):
        for name, abr in STATS_NAMES:
            CharBaseStats.objects.update_or_create(
                char=char, stat=name,
                defaults={'total_value': points[abr] + scrolls[abr],
                          'scrolled_value': scrolls[abr]})

    def _restore(self, owner, char, generation):
        self.client.force_login(owner)
        resp = self.client.post('/restoregeneration/%d/%d/' % (char.pk, generation.pk))
        self.assertEqual(resp.status_code, 302)
        char.refresh_from_db()

    def _totals(self, resp):
        self.assertEqual(resp.status_code, 200)
        return (json.loads(resp.context['stats_base_json']),
                json.loads(resp.context['stats_total_json']))

    def test_the_restored_page_shows_the_points_the_version_was_solved_with(self):
        owner, char, hats = self._build_char_with_items()
        generation = record_solution_generation(char, ModelResultMinimal(
            {'hat': hats[1].id}, self._input(SOLVED_SCROLLS), dict(SOLVED_POINTS)))
        self._write_points(char, LATER_POINTS, LATER_SCROLLS)
        self.client.force_login(owner)
        shown = self._totals(self.client.get(
            '/solutiongeneration/%d/%d/' % (char.pk, generation.pk)))

        self._restore(owner, char, generation)

        spent, scrolled = get_stats_and_scrolled(char)
        self.assertEqual(spent, {name: SOLVED_POINTS[abr] for name, abr in STATS_NAMES})
        self.assertEqual(scrolled, SOLVED_SCROLLS)
        self.assertEqual(self._totals(self.client.get('/solution/%d/' % char.pk)), shown)

    def test_an_old_version_without_points_leaves_the_points_as_they_are(self):
        owner, char, hats = self._build_char_with_items()
        old = ModelResultMinimal({'hat': hats[1].id}, self._input(SOLVED_SCROLLS), None)
        generation = record_solution_generation(char, old)
        self._write_points(char, LATER_POINTS, LATER_SCROLLS)
        before = get_stats_and_scrolled(char)

        self._restore(owner, char, generation)

        self.assertEqual(get_stats_and_scrolled(char), before)
        restored = char.minimal_solution
        self.assertEqual(pickle.loads(restored).item_per_slot.get('hat'), hats[1].id)

    def test_manually_placed_points_are_left_alone(self):
        owner, char, hats = self._build_char_with_items()
        generation = record_solution_generation(char, ModelResultMinimal(
            {'hat': hats[1].id}, self._input(SOLVED_SCROLLS), dict(SOLVED_POINTS)))
        self._write_points(char, LATER_POINTS, LATER_SCROLLS)
        Char.objects.filter(pk=char.pk).update(allow_points_distribution=False)
        before = get_stats_and_scrolled(char)

        self._restore(owner, char, generation)

        self.assertEqual(get_stats_and_scrolled(char), before)

    def test_nothing_else_on_the_build_changes(self):
        owner, char, hats = self._build_char_with_items()
        Char.objects.filter(pk=char.pk).update(
            options=pickle.dumps({'ap_exo': True, 'invented_option': 3}),
            minimum_stats=pickle.dumps({'ap': 11, 'mp': 6}),
            minimum_crits=pickle.dumps({'ch': 40}))
        generation = record_solution_generation(char, ModelResultMinimal(
            {'hat': hats[1].id}, self._input(SOLVED_SCROLLS), dict(SOLVED_POINTS)))
        self._write_points(char, LATER_POINTS, LATER_SCROLLS)
        char.refresh_from_db()
        before = {field: getattr(char, field) for field in UNTOUCHED_FIELDS}

        self._restore(owner, char, generation)

        self.assertEqual({field: getattr(char, field) for field in UNTOUCHED_FIELDS}, before)
