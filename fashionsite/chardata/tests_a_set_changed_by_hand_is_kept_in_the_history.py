# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set changed by hand or imported goes into the build's history before a restore or a new solve replaces it."""
import pickle

from django.test import TestCase

from chardata import tests as history_tests
from chardata.fashion_action import _store_set
from chardata.models import SolutionGeneration
from chardata.solution_history import MAX_GENERATIONS_PER_CHAR, record_solution_generation
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.modelresult import ModelResultMinimal

POINTS = {key: 0 for _name, key in STATS_NAMES}


class ASetChangedByHandIsKeptInTheHistoryTests(TestCase):

    _build_char_with_items = history_tests.SolutionGenerationHistoryTests._build_char_with_items
    _base_input = staticmethod(history_tests.SolutionGenerationHistoryTests._base_input)

    def _set(self, hat):
        return ModelResultMinimal({'hat': hat.id}, self._base_input(), {})

    def _history(self, char):
        return [pickle.loads(bytes(row.minimal_solution)).item_per_slot['hat']
                for row in SolutionGeneration.objects.filter(char=char).order_by('id')]

    def _restore(self, char, generation):
        answer = self.client.post('/restoregeneration/%d/%d/' % (char.pk, generation.pk))
        self.assertEqual(302, answer.status_code)
        char.refresh_from_db()

    def test_a_restore_keeps_the_set_it_replaces_once(self):
        owner, char, hats = self._build_char_with_items()
        generation = record_solution_generation(char, self._set(hats[1]))
        self.client.force_login(owner)
        self._restore(char, generation)
        self.assertEqual([hats[1].id, hats[0].id], self._history(char))
        self._restore(char, SolutionGeneration.objects.get(char=char, pk__gt=generation.pk))
        self._restore(char, generation)
        self.assertEqual([hats[1].id, hats[0].id], self._history(char))

    def test_a_restore_from_a_full_history_keeps_the_entry_it_restores(self):
        owner, char, hats = self._build_char_with_items()
        generations = [record_solution_generation(char, self._set(hats[1 + number % 2]))
                       for number in range(MAX_GENERATIONS_PER_CHAR)]
        self.client.force_login(owner)
        self._restore(char, generations[0])
        self.assertTrue(SolutionGeneration.objects.filter(pk=generations[0].pk).exists())
        self.assertEqual(hats[1].id, pickle.loads(bytes(char.minimal_solution)).item_per_slot['hat'])
        self.assertIn(hats[0].id, self._history(char))
        record_solution_generation(char, self._set(hats[2]))
        self.assertEqual(MAX_GENERATIONS_PER_CHAR, len(self._history(char)))

    def test_a_solve_keeps_the_set_it_replaces_before_its_own(self):
        _owner, char, hats = self._build_char_with_items()
        _store_set(char, POINTS, self._set(hats[1]))
        self.assertEqual([hats[0].id, hats[1].id], self._history(char))
        _store_set(char, POINTS, self._set(hats[2]))
        self.assertEqual([hats[0].id, hats[1].id, hats[2].id], self._history(char))

    def test_the_same_pieces_with_another_rune_or_exo_are_another_set(self):
        owner, char, hats = self._build_char_with_items()
        self.client.force_login(owner)
        generation = record_solution_generation(char, self._set(hats[0]))
        for field in ('dracorunes', 'transcendences', 'placed_exos'):
            with self.subTest(field=field):
                edited = self._set(hats[0])
                setattr(edited, field, {'hat': (hats[0].id, 'rune')})
                char.minimal_solution = pickle.dumps(edited)
                char.save()
                self._restore(char, generation)
                self._restore(char, generation)
                kept = [getattr(pickle.loads(bytes(blob)), field, None) for blob in SolutionGeneration.objects
                        .filter(char=char).values_list('minimal_solution', flat=True)]
                self.assertEqual(1, kept.count({'hat': (hats[0].id, 'rune')}))

    def test_a_first_solve_adds_only_its_own_set(self):
        _owner, char, hats = self._build_char_with_items()
        for empty in (b'', pickle.dumps(ModelResultMinimal({}, self._base_input(), {}))):
            with self.subTest(empty=empty[:4]):
                SolutionGeneration.objects.filter(char=char).delete()
                char.minimal_solution = empty
                char.save()
                _store_set(char, POINTS, self._set(hats[1]))
                self.assertEqual([hats[1].id], self._history(char))
