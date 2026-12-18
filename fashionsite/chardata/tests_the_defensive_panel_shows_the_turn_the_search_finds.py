# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spells page's defensive panel shows the total best_defensive_turn finds, keeps ally rows out of it, and exists for Dofus 3, Beta and Dofus 2 only."""
import io
import os
import re
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.template import Context, Template
from django.test import SimpleTestCase

from chardata import defense_turn, spells_view
from chardata.tests_a_defensive_turn_counts_only_what_lands_on_the_caster import (CLASS, HEAL, LEVEL, SHIELD,
                                                                                  STATS, _begun, _entry)

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'spells.html')


class _Solution(object):

    items = {}
    input = {}

    def __init__(self, stats):
        self.stats = stats

    def get_stats_total(self):
        return dict(self.stats)


def _panel(entries, version='dofus3', ap=12):
    """(panel, turn) for the invented class: the panel the page gets and the turn the search finds."""
    caches['best_turn'].clear()
    stats = dict(STATS, ap=ap)
    with mock.patch.object(defense_turn, 'defense_rows', return_value={CLASS: _begun(entries)}):
        panel = spells_view._best_defense(SimpleNamespace(char_class=CLASS, level=LEVEL), _Solution(stats),
                                          version)
        turn = defense_turn.best_defensive_turn(stats, CLASS, LEVEL, version, ap)
    return panel, turn


class ThePanelTotalIsTheSearchTotalTest(SimpleTestCase):

    def test_the_panel_total_is_the_hp_and_shield_of_the_turn(self):
        for version in defense_turn.VERSIONS:
            with self.subTest(version=version):
                panel, turn = _panel([_entry(1, [HEAL], cost=4, per_turn=2), _entry(2, [SHIELD], per_turn=1)],
                                     version)
                self.assertGreater(turn['hp'], 0)
                self.assertGreater(turn['shield'], 0)
                self.assertEqual(int(round(turn['hp'] + turn['shield'])), panel['total'])
                self.assertEqual(panel['total'], sum(cast['points'] for cast in panel['casts']))
                self.assertEqual(panel['total'], panel['casts'][-1]['running'])
                self.assertEqual(panel['total'], panel['healed'] + panel['shielded'])
                self.assertEqual([cast['spell'] for cast in turn['casts']],
                                 [cast['name'] for cast in panel['casts']])
                self.assertEqual(sum(cast['ap'] for cast in turn['casts']), panel['ap_used'])

    def test_a_row_that_only_lands_on_an_ally_is_listed_apart_and_adds_nothing(self):
        alone, _turn = _panel([_entry(1, [SHIELD], per_turn=1)])
        both, _turn = _panel([_entry(1, [SHIELD], per_turn=1),
                              _entry(2, [dict(HEAL, apart='ally')], aims=('enemy',))])
        self.assertEqual(alone['total'], both['total'])
        self.assertEqual(['Invented 2'], [row['name'] for row in both['on_ally']])
        self.assertGreater(both['on_ally'][0]['points'], 0)
        self.assertNotIn('Invented 2', [cast['name'] for cast in both['casts']])

    def test_a_later_heal_and_a_lasting_resist_are_listed_apart_and_add_nothing(self):
        resist = {'kind': 'resist_percent', 'effect_id': 1076, 'min': 15, 'max': 15, 'duration': 2}
        panel, _turn = _panel([_entry(1, [dict(HEAL, apart='later')]), _entry(2, [resist])])
        self.assertEqual(0, panel['total'])
        self.assertEqual(['Invented 1'], [row['name'] for row in panel['later']])
        self.assertGreater(panel['later'][0]['points'], 0)
        self.assertEqual(['Invented 2'], [row['name'] for row in panel['lasting']])


class OnlyTheVersionsWithDefensiveRowsGetAPanelTest(SimpleTestCase):

    def test_touch_and_retro_get_no_panel_and_run_no_search(self):
        char = SimpleNamespace(char_class='Iop', level=LEVEL)
        for version in ('touch', 'touchbeta', 'retro', 'retrobeta'):
            with self.subTest(version=version):
                with mock.patch.object(defense_turn, 'best_defensive_turn') as search:
                    self.assertIsNone(spells_view._best_defense(char, _Solution(dict(STATS, ap=12)), version))
                search.assert_not_called()


class ThePanelRendersWhatItIsGivenTest(SimpleTestCase):

    def _render(self, panel):
        text = io.open(TEMPLATE, encoding='utf-8').read().replace('\r\n', '\n')
        found = re.search(r'\n    \{% if best_defense %\}\n.*?\n    \{% endif %\}\n', text, re.S)
        self.assertIsNotNone(found)
        return Template('{% load i18n %}' + found.group(0)).render(Context({'best_defense': panel}))

    def test_the_panel_shows_its_total_casts_and_ally_rows_and_nothing_without_a_turn(self):
        panel, _turn = _panel([_entry(1, [SHIELD], per_turn=1),
                               _entry(2, [dict(HEAL, apart='ally')], aims=('enemy',))])
        shown = self._render(panel)
        self.assertIn('id="best-defense"', shown)
        self.assertIn('%d HP restored or shielded' % panel['total'], shown)
        self.assertIn('Invented 1', shown)
        self.assertIn('On an ally, not in the total:', shown)
        self.assertIn('Invented 2', shown)
        self.assertIn('up to %d' % panel['on_ally'][0]['points'], shown)
        self.assertNotIn('No heal or shield lands on you this turn.', shown)
        self.assertNotIn('best-defense', self._render(None))

    def test_a_turn_without_casts_says_so_instead_of_a_zero_total_and_keeps_its_lists(self):
        resist = {'kind': 'resist_percent', 'effect_id': 1076, 'min': 15, 'max': 15, 'duration': 2}
        panel, turn = _panel([_entry(1, [dict(HEAL, apart='later')]), _entry(2, [resist])])
        self.assertEqual([], turn['casts'])
        shown = self._render(panel)
        self.assertIn('No heal or shield lands on you this turn.', shown)
        self.assertNotIn('HP restored or shielded', shown)
        self.assertNotIn('AP used', shown)
        self.assertNotIn('best-combo-casts', shown)
        self.assertIn('Lasting protection, not in the total:', shown)
        self.assertIn('Invented 2', shown)
        self.assertIn('up to %d' % panel['later'][0]['points'], shown)
