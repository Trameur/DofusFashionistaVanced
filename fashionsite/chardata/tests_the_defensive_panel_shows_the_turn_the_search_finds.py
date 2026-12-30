# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spells page's defensive panel shows the total best_defensive_turn finds, keeps ally rows out of it, and gives the protections of Dofus Retro their value and no total."""
import json
import os
import tempfile
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.template.loader import render_to_string
from django.test import SimpleTestCase

from chardata import defense_turn, spells_view
from chardata.tests_a_defensive_turn_counts_only_what_lands_on_the_caster import (CLASS, HEAL, LEVEL, SHIELD,
                                                                                  STATS, _begun, _entry)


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


    def test_a_shield_the_next_hit_takes_off_is_listed_with_its_points_and_adds_nothing(self):
        panel, _turn = _panel([_entry(1, [dict(SHIELD, apart='next_hit')]), _entry(2, [dict(SHIELD, apart='state')])])
        self.assertEqual(0, panel['total'])
        points = int(round(LEVEL * SHIELD['min'] / 100.0))
        self.assertEqual([('Invented 1', points, True), ('Invented 2', points, False)],
                         [(row['name'], row['points'], row['up_to']) for row in panel['conditional']])

    def test_new_rows_under_the_same_game_version_are_searched_anew(self):
        char = SimpleNamespace(char_class=CLASS, level=LEVEL)
        caches['best_turn'].clear()
        totals = []
        real = defense_turn._generated('touch')
        for percent in (100, 300):
            row = dict(SHIELD, min=percent, max=percent)
            with tempfile.TemporaryDirectory() as folder:
                with open(os.path.join(folder, 'touch.json'), 'w', encoding='utf-8') as handle:
                    entry = {key: value for key, value in _entry(1, [row], per_turn=1).items() if key != 'invented'}
                    json.dump({'tag': real['tag'], 'states': {}, 'incurable_states': [], 'cut': {},
                               'classes': {CLASS: [entry]}}, handle)
                defense_turn._generated.cache_clear()
                with mock.patch.object(defense_turn, 'ROWS_DIR', folder):
                    totals.append(spells_view._best_defense(char, _Solution(dict(STATS, ap=12)), 'touch')['total'])
        defense_turn._generated.cache_clear()
        caches['best_turn'].clear()
        self.assertEqual([LEVEL, 3 * LEVEL], totals)


class OnlyTheVersionsWithDefensiveRowsGetAPanelTest(SimpleTestCase):

    def test_touch_gets_a_panel_of_the_turn_its_own_rows_give(self):
        char = SimpleNamespace(char_class='Iop', level=LEVEL)
        row = {'kind': 'shield_percent_level', 'effect_id': 2849, 'min': 200, 'max': 200}
        for version in ('touch', 'touchbeta'):
            caches['best_turn'].clear()
            generated = dict(defense_turn._generated(version), classes={'Iop': [_entry(1, [row], per_turn=1)]})
            with self.subTest(version=version), \
                    mock.patch.object(defense_turn, '_generated', return_value=generated):
                panel = spells_view._best_defense(char, _Solution(dict(STATS, ap=12)), version)
                self.assertEqual((2 * LEVEL, 2 * LEVEL, 0), (panel['total'], panel['shielded'], panel['healed']))
        caches['best_turn'].clear()

    def test_a_version_without_rows_gets_no_panel_and_runs_no_search(self):
        char = SimpleNamespace(char_class='Iop', level=LEVEL)
        with mock.patch.object(defense_turn, 'best_defensive_turn') as search:
            self.assertIsNone(spells_view._best_defense(char, _Solution(dict(STATS, ap=12)), 'wakfu'))
        search.assert_not_called()


class ARetroProtectionHasAValueAndNoTotalTest(SimpleTestCase):

    def _shown(self, char_class, version='retro', **stats):
        caches['best_turn'].clear()
        panel = spells_view._best_defense(SimpleNamespace(char_class=char_class, level=200),
                                          _Solution(dict(STATS, ap=12, **stats)), version)
        return panel, render_to_string('chardata/best_defense.html', {'best_defense': panel})

    def test_a_feca_turn_says_no_heal_lands_and_lists_its_armours_at_their_base_value(self):
        for version in ('retro', 'retrobeta'):
            panel, shown = self._shown('Feca', version)
            values = {row['name']: row['amounts'] for row in panel['lasting'] if row.get('amounts')}
            with self.subTest(version=version):
                self.assertEqual((0, []), (panel['total'], panel['casts']))
                self.assertEqual([['-14 per hit'], ['-900 per hit'], ['-16 per hit'], ['45% resistance']],
                                 [found for found in values.values()][:4])
                self.assertIn('-900 per hit', shown)
                self.assertIn('No heal lands on you this turn.', shown)
                self.assertIn('This version has no shield points', shown)
                self.assertNotIn('No heal or shield', shown)

    def test_a_protection_cast_on_a_summon_is_listed_on_an_ally_with_its_value(self):
        panel, shown = self._shown('Osamodas')
        self.assertIn(['-14 per hit', '-21 per hit'], [row.get('amounts') for row in panel['on_ally']])
        self.assertIn('+201-250 vitality', shown.split('best-defense-on-ally')[1])
        self.assertEqual([], panel['lasting'])

    def test_an_eniripsa_total_is_hp_restored_and_never_names_shields(self):
        panel, shown = self._shown('Eniripsa')
        self.assertGreater(panel['total'], 0)
        self.assertIn('{:,} HP restored<'.format(panel['total']), shown)
        self.assertNotIn('shielded', shown)
        self.assertNotIn('shields: 0', shown)
        self.assertIn('Critical failure is not counted', shown)

    def test_a_version_with_shields_keeps_its_wording_and_shows_no_value_per_hit(self):
        for version in defense_turn.VERSIONS:
            if not defense_turn.has_shields(version):
                continue
            for char_class in ('Feca', 'Eniripsa', 'Iop'):
                panel, shown = self._shown(char_class, version)
                with self.subTest(version=version, char_class=char_class):
                    self.assertNotIn('This version has no shield points', shown)
                    self.assertNotIn('Critical failure', shown)
                    for listed, name in (('lasting', 'lasting'), ('on_ally', 'on-ally')):
                        rows = shown.split('best-defense-%s' % name)[-1].split('</ul>')[0] if panel[listed] else ''
                        self.assertEqual(sum(1 for row in panel[listed] if row['points']),
                                         rows.count('best-combo-damage'))


class ThePanelRendersWhatItIsGivenTest(SimpleTestCase):

    def _render(self, panel):
        return render_to_string('chardata/best_defense.html', {'best_defense': panel})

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

    def test_only_a_shield_gone_at_the_next_hit_shows_its_points_among_the_conditional_ones(self):
        panel, _turn = _panel([_entry(1, [dict(SHIELD, apart='next_hit')]), _entry(2, [dict(SHIELD, apart='state')])])
        shown = self._render(panel)
        self.assertEqual(1, shown.count('up to %d' % round(LEVEL * SHIELD['min'] / 100.0)))
        self.assertIn('Invented 2', shown)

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
