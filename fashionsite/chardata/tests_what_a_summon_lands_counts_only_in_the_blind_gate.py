# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What one summon lands in one of its turns is damage the blind gate counts as left out, and nothing else reads it."""
import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import default_elements, summon_damage, weight_tuning as tuning
from chardata.spell_combo import best_turn, castable_spells
from chardata.spell_reference import get_spell_reference
from chardata.summon_damage import NO_LIMIT, casts_allowed, stats_of, summon_table, summoned_damage_per_ap, turn_damage
from fashionistapulp.structure import get_structure, set_current_game_version

ROOT = Path(__file__).resolve().parents[2]
VERSIONS = ('dofus3', 'beta')
LEVEL = 200
WORN = {'str': 400, 'int': 400, 'cha': 400, 'agi': 400, 'pow': 100, 'dam': 40, 'hp': 4000, 'ap': 12}


def _cast(ap=2, low=10, high=None, per_turn=0, per_target=0, cooldown=0, element=1, rows=None, **more):
    rows = rows or [{'element': element, 'min': low, 'max': low if high is None else high}]
    return dict({'spell': 1, 'ap': ap, 'per_turn': per_turn, 'per_target': per_target, 'cooldown': cooldown,
                 'rows': rows}, **more)


def _summon(casts, ap=6, stats=None, shares=None):
    return {'monster': 1, 'monster_name': 'Beast', 'ap': ap, 'stats': stats or {}, 'summoner_shares': shares or {},
            'casts': casts}


def _landed(casts, ap=6, **stats):
    summon = _summon(casts, ap, stats)
    return turn_damage(summon, stats_of(summon, 0, 1))


class OneTurnOfASummonTests(SimpleTestCase):

    def test_it_spends_its_full_ap(self):
        self.assertEqual(30, _landed([_cast(ap=2)], ap=6))
        self.assertEqual(30, _landed([_cast(ap=2)], ap=7))

    def test_it_keeps_to_its_casts_per_turn_and_per_target(self):
        self.assertEqual(20, _landed([_cast(per_turn=2)]))
        self.assertEqual(10, _landed([_cast(per_turn=2, per_target=1)]))

    def test_an_attack_with_a_cooldown_is_cast_once(self):
        self.assertEqual(10, _landed([_cast(cooldown=2)]))

    def test_it_picks_the_attacks_that_land_the_most(self):
        casts = [_cast(ap=3, low=25, per_target=1), _cast(ap=2, low=15, per_target=2), _cast(ap=4, low=29)]
        self.assertEqual(44, _landed(casts, ap=6))

    def test_an_attack_that_kills_it_ends_its_turn(self):
        self.assertEqual(50, _landed([_cast(ap=2, low=10), _cast(ap=2, low=30, dies=True)], ap=6))

    def test_the_power_an_attack_gives_raises_the_next_ones_up_to_its_stacks(self):
        giving = _cast(rows=[{'element': 1, 'min': 10, 'max': 10}, {'power': 100}], stack=1)
        self.assertEqual(10 + 20 + 20, _landed([giving], ap=6))

    def test_a_roll_counts_as_the_middle_of_its_dice(self):
        self.assertEqual(11, _landed([_cast(low=10, high=12, per_turn=1)]))

    def test_an_attack_with_no_limit_is_only_held_by_the_ap(self):
        self.assertEqual(NO_LIMIT, casts_allowed(_cast()))


class TheCharacteristicsOfASummonTests(SimpleTestCase):

    def test_its_own_gain_one_percent_per_level_of_the_summoner(self):
        summon = _summon([_cast()], stats={'strength': 100, 'damage_bonus': 10})
        stats = stats_of(summon, 200, 1)
        self.assertEqual((300, 10), (stats['strength'], stats['damage_bonus']))
        self.assertEqual(150, stats_of(summon, 50, 1)['strength'])

    def test_the_share_of_the_summoner_is_not_raised_by_the_level(self):
        summon = _summon([_cast()], stats={'strength': 100}, shares={'strength': 50, 'agility': 100})
        stats = stats_of(summon, 200, 1, {'strength': 400, 'agility': 300})
        self.assertEqual((500, 300), (stats['strength'], stats['agility']))

    def test_a_best_element_attack_strikes_in_its_highest_characteristic(self):
        self.assertEqual(40, _landed([_cast(element=-1, per_turn=1)], agility=300, strength=100))

    def test_the_elemental_guardian_lands_one_cast_at_three_times_its_characteristics(self):
        for version in VERSIONS:
            rank = summon_table(version)['spells']['13720']['ranks'][-1]
            cast, = rank['summon']['casts']
            row, = cast['rows']
            raised = 100 + 3 * rank['summon']['stats']['strength']
            hit = (row['min'] * raised // 100 + row['max'] * raised // 100) / 2.0
            with self.subTest(version=version):
                self.assertEqual((hit / rank['ap'],) * 2, summoned_damage_per_ap(version, 13720, LEVEL))

    def test_a_row_the_summoner_casts_itself_strikes_with_its_characteristics(self):
        summon = _summon([_cast(rows=[{'element': 1, 'min': 10, 'max': 10, 'by': 'summoner'}], per_turn=1)],
                         stats={'strength': 900})
        summoner = {'strength': 200}
        self.assertEqual(30, turn_damage(summon, stats_of(summon, LEVEL, 1, summoner), summoner))


class TheShareTests(SimpleTestCase):
    """A class spell of 30 for 2 AP beside a Beast that lands 10 once for a spell of 2 AP, on 100 everywhere."""

    SEEN = 30 * 2 / 2.0
    BEAST = 10 / 2.0

    def _table(self, shares=None, low=10, highest=None, unknown=False):
        summon = _summon([_cast(ap=3, low=low, per_target=1)], shares=shares)
        if unknown:
            summon = dict({'monster': 1, 'monster_name': 'Beast', 'unknown': 'needs_a_state'},
                          **({'highest': _summon([_cast(ap=3, low=highest, per_target=1)])} if highest else {}))
        return {'percent_per_level': 1, 'spells': {'2': {'name': 'Claw', 'ranks': [
            {'level': 100, 'ap': 2, 'summon': summon}]}}}

    def _share(self, table, *more, char=100, element='fire', claw='Summons a Beast that can inflict Earth damage.',
               own=()):
        row = SimpleNamespace(min_dam=30, max_dam=30, element=element)
        castables = [SimpleNamespace(spell_id=1, cost=2, plain_alternatives=[[row]], alternatives=[], waiting_plain=[])]
        if own:
            castables.append(SimpleNamespace(
                spell_id=2, cost=2, plain_alternatives=[], alternatives=[],
                waiting_plain=[(SimpleNamespace(min_dam=low, max_dam=low, element='earth'), 'state') for low in own]))
        texts = ('Inflicts Fire damage.', claw) + more
        entries = [{'id': place, 'description': {'en': text}} for place, text in enumerate(texts, 1)]
        with mock.patch('chardata.spell_reference.get_spell_reference', return_value={'Cls': entries}), \
                mock.patch('chardata.spell_buffs.get_damage_spells_for_version', return_value={'Cls': []}), \
                mock.patch('chardata.spell_combo.castable_spells', return_value=castables), \
                mock.patch('chardata.default_elements.default_elements_table',
                           return_value={'gear': {'200': {'char': char, 'pow': 700, 'dam': 900, 'cridam': 800}}}), \
                mock.patch.object(summon_damage, 'summon_table', return_value=table):
            return tuning.visible_damage_share('Cls', LEVEL, 'dofus3')

    def test_what_the_summon_lands_per_ap_of_its_spell_is_left_out(self):
        self.assertAlmostEqual(self.SEEN / (self.SEEN + self.BEAST), self._share(self._table()))

    def test_a_summon_takes_its_share_of_the_characteristic_the_class_spells_are_priced_with(self):
        self.assertAlmostEqual(self.SEEN / (self.SEEN + 1.5 * self.BEAST), self._share(self._table({'strength': 50})))

    def test_a_summon_that_takes_every_characteristic_weighs_the_same_whatever_the_reference_gives(self):
        for char in (0, 100, 400):
            with self.subTest(char=char):
                self.assertAlmostEqual(0.75, self._share(self._table({'strength': 100}), char=char))

    def test_power_flat_damage_and_critical_damage_of_the_reference_stay_out(self):
        shares = {'percent_damage_bonus': 100, 'damage_bonus': 100, 'earth_damage_bonus': 100}
        self.assertEqual(self._share(self._table()), self._share(self._table(shares)))

    def test_the_share_does_not_depend_on_the_element_of_the_cell(self):
        self.assertEqual(1, len({self._share(self._table(), element=element)
                                 for element in ('neut', 'earth', 'fire', 'water', 'air', 'best')}))

    def test_a_summon_whose_description_names_no_damage_counts_too(self):
        self.assertAlmostEqual(self.SEEN / (self.SEEN + self.BEAST),
                               self._share(self._table(), claw='Places a Beast.'))

    def test_the_summons_of_every_class_count(self):
        table = self._table()
        table['spells']['3'] = table['spells']['2']
        self.assertAlmostEqual(self.SEEN / (self.SEEN + 2 * self.BEAST), self._share(table, 'Places a Beast.'))
        for version in VERSIONS:
            with self.subTest(version=version):
                share = tuning.visible_damage_share('Ecaflip', LEVEL, version)
                with mock.patch.object(summon_damage, 'summon_table',
                                       return_value={'percent_per_level': 1, 'spells': {}}):
                    self.assertLess(share, tuning.visible_damage_share('Ecaflip', LEVEL, version))

    def test_a_hit_the_spell_already_has_a_row_for_counts_once(self):
        waiting = 10 * 2 / 2.0
        self.assertAlmostEqual(self.SEEN / (self.SEEN + waiting),
                               self._share(self._table(), claw='Places a Beast.', own=(10,)))
        self.assertAlmostEqual(self.SEEN / (self.SEEN + 11 * 2 / 2.0 + self.BEAST),
                               self._share(self._table(), claw='Places a Beast.', own=(11,)))

    def test_a_summon_the_data_already_left_unpriced_stays_unknown_while_the_files_do_not_settle_it(self):
        self.assertIsNone(self._share(self._table(unknown=True)))
        self.assertIsNone(self._share(self._table(unknown=True, highest=1)))

    def test_any_other_unsettled_summon_counts_for_the_most_it_can_land_when_the_verdict_holds(self):
        share = self._share(self._table(unknown=True, highest=10), claw='Places a Beast.')
        self.assertAlmostEqual(self.SEEN / (self.SEEN + self.BEAST), share)

    def test_any_other_unsettled_summon_leaves_the_share_unknown_when_it_decides_the_verdict(self):
        self.assertIsNone(self._share(self._table(unknown=True, highest=40), claw='Places a Beast.'))
        self.assertIsNone(self._share(self._table(unknown=True), claw='Places a Beast.'))

    def test_a_summon_the_file_does_not_hold_leaves_the_share_unknown(self):
        self.assertIsNone(self._share({'percent_per_level': 1, 'spells': {}}))

    def test_the_characteristic_is_the_one_the_stored_reference_gear_gives(self):
        for version in VERSIONS + ('dofus2', 'touch', 'retro'):
            stored = json.loads((Path(default_elements.DIRECTORY) / ('%s.json' % version)).read_text(encoding='utf-8'))
            with self.subTest(version=version):
                self.assertEqual(stored['gear']['200']['char'], tuning.gate_characteristic(LEVEL, version))
                self.assertEqual(stored['gear']['50']['char'], tuning.gate_characteristic(60, version))

    def test_a_version_without_a_file_lands_nothing(self):
        self.assertEqual({'spells': {}}, summon_table('dofus2'))
        self.assertEqual((0.0, 0.0), summoned_damage_per_ap('dofus2', 13720, LEVEL))

    def test_the_threshold_has_not_moved(self):
        self.assertEqual(0.75, tuning.BLIND_SHARE)


class NothingElseReadsItTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.addCleanup(caches['best_turn'].clear)

    def _turns(self, version):
        set_current_game_version(version)
        caches['best_turn'].clear()
        stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
        stats.update(WORN)
        return {char_class: best_turn(stats, castable_spells(char_class, LEVEL, version), WORN['ap'],
                                      game_version=version)
                for char_class in sorted(get_spell_reference(version))}

    def test_every_best_turn_is_the_same_without_the_summon_file(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                turns = self._turns(version)
                with mock.patch.object(summon_damage, 'summon_table', side_effect=AssertionError('read by a turn')):
                    self.assertEqual(turns, self._turns(version))
                self.assertGreater(sum(1 for total, _casts in turns.values() if total > 0), 15)

    def test_only_the_weight_tuner_names_it(self):
        named = re.compile(r'\bsummon_damage\b')
        readers = {path.relative_to(ROOT).as_posix() for folder in ('fashionsite', 'fashionistapulp')
                   for path in (ROOT / folder).rglob('*.py')
                   if not path.name.startswith('tests') and named.search(path.read_text(encoding='utf-8'))}
        self.assertEqual({'fashionsite/chardata/weight_tuning.py', 'fashionsite/chardata/summon_damage.py'}, readers)
