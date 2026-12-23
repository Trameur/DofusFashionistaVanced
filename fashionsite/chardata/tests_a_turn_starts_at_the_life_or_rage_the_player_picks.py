# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Sacrier's Suffering and the Ouginak's Rage raise the casts made after them, from the life or the Rage the turn starts at."""
import html
import os
import re
from contextlib import ExitStack
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase
from django.utils.translation import override

from chardata import spell_combo, spells_view
from chardata.encoded_char_id import encode_char_id
from chardata.solution import get_solution
from chardata.spell_combo import (best_turn, castable_spells, caster_gauge, gauge_by_cast, gauge_final,
                                  same_turn, starting_values)
from chardata.targets import Target
from chardata.tests_a_duel_reads_the_same_function_both_ways import fake_build, turn_patches
from chardata.tests_the_panel_names_the_stats_it_leaves_out import LANGUES, _AvecDesBuilds
from fashionistapulp.structure import get_structure, set_current_game_version

GAUGED = {'Sacrier': [100, 80, 60, 40, 20, 5], 'Ouginak': [0, 1, 2, 3]}
STARTS = dict(GAUGED, Pandawa=[0, 1])
VERSIONS = ('dofus3', 'beta')
STATS = {'str': 800, 'int': 300, 'cha': 300, 'agi': 300, 'pow': 100, 'dam': 40, 'hp': 4000, 'ap': 11}
BEAST = 3
BERSERK, GASH, NEW_MOON, WATCHDOG, CANINE, GANGRENE, CERBERUS = (
    'Berserk', 'Gash', 'New Moon', 'Watchdog', 'R-Canine', 'Gangrene', 'Cerberus')


def _stats(version='dofus3', **wanted):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update(STATS, **wanted)
    return stats


def _total(char_class, order, start=None, version='dofus3', stats=None):
    """[damage] of these casts in this order, None when one cannot be made."""
    spells = castable_spells(char_class, 200, version, start=start)
    turn = same_turn(stats or _stats(version), spells, 30, [(name, 0) for name in order], game_version=version)
    return turn and [damage for _name, damage in turn]


class _Dofus3(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')


class TheGaugesTests(_Dofus3):

    def test_only_three_classes_of_two_versions_have_one(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'touchbeta', 'retro', 'retrobeta'):
            for char_class in ('Sacrier', 'Ouginak', 'Pandawa', 'Iop', 'Cra'):
                with self.subTest(version=version, char_class=char_class):
                    self.assertEqual(STARTS.get(char_class, []) if version in VERSIONS else [],
                                     starting_values(version, char_class))

    def test_suffering_rises_by_a_level_each_tenth_of_life_lost(self):
        for version in VERSIONS:
            gauge = caster_gauge(version, 'Sacrier')
            found = [gauge_final(gauge, life) for life in (100, 99, 90, 89, 50, 30, 29, 10, 9, 0)]
            self.assertEqual([0, 1, 1, 3, 14, 23, 26, 28, 30, 30], found)

    def test_the_beast_form_is_three_rage_away_and_gives_twenty_percent(self):
        for version in VERSIONS:
            gauge = caster_gauge(version, 'Ouginak')
            self.assertEqual([0, 0, 0, 20], [gauge_final(gauge, rage) for rage in range(4)])
            spells = castable_spells('Ouginak', 200, version)
            self.assertEqual([0, 1, 2, 3, 3], gauge_by_cast(spells, [(WATCHDOG, 0)] * 4))


class ACastRaisesOnlyTheOnesAfterItTests(_Dofus3):

    def test_berserk_lends_twenty_three_percent_final_and_ten_percent_spell_damage_to_the_next_cast(self):
        alone, = _total('Sacrier', ['Clobbering'])
        before, _berserk = _total('Sacrier', ['Clobbering', BERSERK])
        _berserk, after = _total('Sacrier', [BERSERK, 'Clobbering'])
        self.assertAlmostEqual(alone, before)
        self.assertAlmostEqual(alone * 1.23 * 1.10, after)

    def test_a_share_of_hp_falls_with_the_life_left(self):
        full, = _total('Sacrier', ['Punishment'])
        half, = _total('Sacrier', ['Punishment'], start=40)
        self.assertAlmostEqual(full * 0.4, half, delta=1)

    def test_the_third_rage_counts_from_the_fourth_cast(self):
        first, second, third, fourth = _total('Ouginak', [WATCHDOG, GANGRENE, WATCHDOG, CERBERUS])
        self.assertAlmostEqual(first, third)
        self.assertEqual(0, second)
        plain, = _total('Ouginak', [CERBERUS])
        self.assertNotAlmostEqual(plain, fourth)
        raised, = _total('Ouginak', [WATCHDOG], start=BEAST)
        self.assertAlmostEqual(first * 1.2, raised)

    def test_a_spell_spending_rage_needs_one_and_no_beast_form(self):
        for start, castable in ((0, False), (1, True), (2, True), (BEAST, False)):
            with self.subTest(start=start):
                self.assertEqual(castable, _total('Ouginak', [CANINE], start=start) is not None)

    def test_new_moon_waits_for_no_rage_and_is_not_cast_in_beast_form(self):
        _moon, after = _total('Ouginak', [NEW_MOON, WATCHDOG])
        plain, = _total('Ouginak', [WATCHDOG])
        self.assertAlmostEqual(plain * 1.2, after)
        self.assertIsNone(_total('Ouginak', [NEW_MOON], start=BEAST))

    def test_the_search_finds_what_the_plain_one_does_and_replays_it(self):
        target = Target(version='dofus3', percent=(0, 25, 0, 10, -20), flat=(0, 20, 0, 7, 0),
                        received=(15, 25, 0), is_player=True)
        for char_class, starts in STARTS.items():
            for start in starts:
                spells = castable_spells(char_class, 200, 'dofus3', start=start)
                for aim in (None, target):
                    with self.subTest(char_class=char_class, start=start, aim=aim is not None):
                        asked = dict(game_version='dofus3', target=aim)
                        quick, order = spell_combo._search_best_turn(_stats(), spells, 7, **asked)
                        with mock.patch.object(spell_combo, 'CEILING_SCORES', -1):
                            plain, _order = spell_combo._search_best_turn(_stats(), spells, 7, **asked)
                        self.assertAlmostEqual(plain, quick, places=6)
                        again = same_turn(_stats(), spells, 7, order, **asked)
                        self.assertAlmostEqual(quick, sum(damage for _name, damage in again), places=6)

    def test_two_starts_never_share_a_remembered_turn(self):
        for char_class, starts in GAUGED.items():
            totals = [best_turn(_stats(), castable_spells(char_class, 200, 'dofus3', start=start), 11,
                                game_version='dofus3')[0] for start in (starts[0], starts[-1], starts[0])]
            with self.subTest(char_class=char_class):
                self.assertLess(totals[0], totals[1])
                self.assertEqual(totals[0], totals[2])


class ThePanelTests(_Dofus3):

    def _combo(self, char_class, version='dofus3', **asked):
        stack = ExitStack()
        with stack:
            for patch in turn_patches():
                stack.enter_context(patch)
            char, solution = fake_build(version, 1, 'A', char_class, STATS)
            return spells_view._best_combo(char, solution, version, **asked)

    def test_the_choice_exists_for_the_three_classes_alone(self):
        for version in ('dofus3', 'beta', 'dofus2'):
            for char_class in ('Sacrier', 'Ouginak', 'Pandawa', 'Iop'):
                with self.subTest(version=version, char_class=char_class):
                    start = self._combo(char_class, version)['start']
                    if version == 'dofus2' or char_class not in STARTS:
                        self.assertIsNone(start)
                    else:
                        self.assertEqual(STARTS[char_class], [option['value'] for option in start['options']])
                        self.assertEqual([True] + [False] * (len(start['options']) - 1),
                                         [option['selected'] for option in start['options']])

    def test_a_value_the_list_does_not_hold_is_the_default_one(self):
        for char_class in STARTS:
            self.assertEqual(self._combo(char_class), self._combo(char_class, start=77))

    def test_every_language_names_the_state_as_the_game_does(self):
        names = {'en': ('40% (Suffering 6)', 'Animal Form'), 'fr': ('40% (Souffrance 6)', 'Forme Bestiale'),
                 'es': ('40% (Sufrimiento 6)', 'Forma Bestial'), 'pt': ('40% (Sofrimento 6)', 'Forma Bestial'),
                 'de': ('40% (Leid 6)', 'Bestialische Form')}
        for language in LANGUES:
            with self.subTest(language=language), override(language):
                self.assertEqual(names[language],
                                 (self._combo('Sacrier')['start']['options'][3]['label'],
                                  self._combo('Ouginak')['start']['options'][-1]['label']))

    def test_a_pandawa_starts_sober_or_drunk_in_every_language(self):
        named = {'en': ('State at the start of the turn', 'Sober', 'Drunk'),
                 'fr': ('\u00c9tat au d\u00e9but du tour', 'Sobre', 'Saoul'),
                 'es': ('Estado al principio del turno', 'Sobrio', 'Borracho'),
                 'pt': ('Estado no in\u00edcio do turno', 'S\u00f3brio', 'B\u00eabado'),
                 'de': ('Zustand zu Beginn der Runde', 'N\u00fcchtern', 'Betrunken')}
        for language in LANGUES:
            with self.subTest(language=language), override(language):
                start = self._combo('Pandawa')['start']
                self.assertEqual(named[language],
                                 (start['label'], *(option['label'] for option in start['options'])))

    def test_a_cast_changing_the_state_says_which_one_the_next_casts_get(self):
        with override('en'):
            notes = [cast['note'] for cast in self._combo('Ouginak', start=2)['casts']]
        self.assertIn('Animal Form: +20% final damage', notes)


class ThePageTests(_AvecDesBuilds):

    def _build_of(self, char_class):
        char = self._build_ordinaire()
        char.char_class = char_class
        char.save()
        patcher = mock.patch.object(type(get_solution(char)), 'get_stats_total', return_value=_stats())
        patcher.start()
        self.addCleanup(patcher.stop)
        caches['best_turn'].clear()
        return char

    def _chosen(self, page):
        shown = re.search(r'<select[^>]* id="best-combo-start".*?</select>', page, re.S)
        return shown and [int(value) for value in re.findall(
            r'<option selected="" value="(\d+)">', shown.group(0))]

    def test_owner_and_guest_start_from_the_address_and_nothing_is_stored(self):
        for char_class, starts in STARTS.items():
            char = self._build_of(char_class)
            before = type(char).objects.filter(pk=char.pk).values().get()
            encoded = encode_char_id(char.pk)
            owned = '/spells/%d/' % char.pk
            shared = spells_view.spells_linked_path(char, encoded)
            for address, posted in ((owned, '/best_combo/%d/' % char.pk),
                                    (shared, '/best_combo_linked/%s/' % encoded)):
                with self.subTest(char_class=char_class, address=address):
                    if address == shared:
                        self.client.cookies.clear()
                    for asked, chosen in (({}, starts[0]), ({'start': starts[-1]}, starts[-1]),
                                          ({'start': '-1'}, starts[0]), ({'start': 'x'}, starts[0])):
                        page = self.client.get(address, asked, follow=True).content.decode('utf-8')
                        self.assertEqual([chosen], self._chosen(page))
                        combo = self.client.post(posted, asked).json()['best_combo']
                        self.assertEqual([chosen], [option['value'] for option in combo['start']['options']
                                                    if option['selected']])
            self.assertEqual(before, type(char).objects.filter(pk=char.pk).values().get())

    def test_another_class_shows_no_choice(self):
        page = self.client.get('/spells/%d/' % self._build_of('Iop').pk, {'start': 2}).content.decode('utf-8')
        self.assertIsNone(self._chosen(page))


class TheGeneratorTests(SimpleTestCase):

    def _reader(self):
        from chardata.tests import itemscraper_module
        return itemscraper_module('caster_gauges')

    @staticmethod
    def _level_row(gates, child):
        return {'effect_id': 1160, 'target_mask': 'C,' + gates, 'triggers': 'I', 'flags': 0, 'delay': 0,
                'dice': {'min': child, 'max': 1}}

    def _suffering(self, *gates):
        raised = {number: {'levels': [{'grade': 1, 'effects': [
            {'effect_id': 1171, 'target_mask': 'C', 'triggers': 'I', 'flags': 0, 'delay': 0,
             'dice': {'min': number, 'max': 0}}]}]} for number in (1, 2, 3)}
        spell = {'ankama_id': 9, 'levels': [{'grade': 1, 'effects': [
            self._level_row(gate, number + 1) for number, gate in enumerate(gates)]}]}
        return self._reader()._suffering(spell, raised)

    def test_life_levels_are_read_from_their_masks(self):
        self.assertEqual([(50, 1), (20, 2), (0, 3)], self._suffering('v50', 'v20,V50', 'V20'))

    def test_life_levels_leaving_a_gap_stop_the_generator(self):
        with self.assertRaises(SystemExit):
            self._suffering('v50', 'v20,V40', 'V20')

    def test_a_beast_form_whose_card_lets_the_weapon_hit_stops_the_generator(self):
        reader = self._reader()
        card_id, quote = reader.NO_WEAPON_CARD
        card = {'description_fr': 'Interdit l\'usage %s.' % quote, 'levels': [{'effects': [
            {'effect_id': 950, 'target_mask': 'C', 'triggers': 'I', 'flags': 0, 'delay': 0, 'value': 5,
             'dice': {'min': 0, 'max': 0}}]}]}
        values = [frozenset(), frozenset({5})]
        self.assertEqual([1], reader._values_without_weapon(values, {card_id: card}))
        with self.assertRaises(SystemExit):
            reader._values_without_weapon(values, {card_id: dict(card, description_fr='Plus rien.')})
