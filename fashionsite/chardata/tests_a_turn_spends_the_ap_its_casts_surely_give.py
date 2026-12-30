# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A damage turn spends the AP its casts surely give their caster in it, read from the client's rows, and nothing more."""
import copy
import random
import re
from types import SimpleNamespace
from unittest import mock

from django.template import Context, Template
from django.template.loader import get_template
from django.test import SimpleTestCase
from django.utils import translation

from chardata import solution_scores, spell_combo, weapon_terms
from chardata.defense_turn import Aim, defense_rows
from chardata.management.commands import store_default_elements as defaults
from chardata.spell_combo import (_search_best_turn, _turn_key, ap_back, ap_back_by_cast, ap_back_for_version,
                                  castable_spells, counter_views_by_cast)
from chardata.spell_buffs import _buff_value
from chardata.spells_view import _limit_notes, _with_ap_back_note

VERSIONS = ('dofus3', 'beta', 'dofus2')
TOLD_VERSIONS = VERSIONS + ('touch', 'touchbeta')
TOP = 200
PRECIPITATION, TRIBUTE, BESTIAL_PACT = 13114, 13713, 31141
CHAOTIC_SCYTHE = 26011
STATS = {'str': 600, 'int': 600, 'cha': 600, 'agi': 600, 'pow': 200, 'dam': 60, 'ch': 40, 'cridam': 50,
         'hp': 4200, 'pshdam': 60, 'range': 4, 'neutdam': 40, 'earthdam': 40, 'firedam': 40, 'waterdam': 40,
         'airdam': 40, 'perspedam': 5, 'perweadam': 0, 'heals': 40}
FIRST = 9000000
AIR = 70


def _module():
    from chardata.tests import itemscraper_module
    return itemscraper_module('ap_given_back')


def _effect(wording, low=0, high=0, mask='C', effect_id=1, triggers='I', **more):
    effect = {'effect_id': effect_id, 'dice': {'min': low, 'max': high}, 'target_mask': mask, 'triggers': triggers,
              'delay': 0, 'random': 0, 'duration': 0, 'flags': 79, 'value': 0,
              'zone': {'shape': 80, 'param1': 1, 'param2': 0},
              'effect_metadata': {'category': 0, 'characteristic': 0, 'description': {'en': wording}}}
    effect.update(more)
    return effect


def _gives(amount, mask='C', **more):
    return _effect('#1 to #2 AP', amount, 0, mask, 111, duration=1, **more)


def _marks(state, mask='A', **more):
    return _effect('#3 state', 0, 0, mask, 950, value=state, duration=1, **more)


def _spell(number, *effects, low=0, high=5, criterion='', critical=(), **more):
    level = dict({'grade': 1, 'min_player_level': 1, 'ap_cost': 2, 'range': {'min': low, 'max': high},
                  'effects': list(effects), 'critical_effects': list(critical), 'states_criterion': criterion,
                  'critical_hit_probability': 10 if critical else 0}, **more)
    return {'ankama_id': FIRST + number, 'name': {'en': 'Invented %d' % number}, 'levels': [level]}


def _read(*spells, hits=(), buffs=None):
    """(table, {spell number: why its AP is not counted}) of a class of these spells."""
    module = _module()
    reader = module.ClassReader({spell['ankama_id']: spell for spell in spells}, module.gd.kinds_by_wording('dofus3'),
                                spells, {FIRST + number for number in hits},
                                {FIRST + number: stats for number, stats in (buffs or {}).items()})
    return reader.table(), {entry['spell_id'] - FIRST: entry['why'] for entry in reader.named()}


def _given(table, *numbers):
    """The AP these casts give one after the other."""
    spells = {entry['spell_id'] - FIRST: table['steps'][entry['steps'][0]] for entry in (table or {'spells': ()})['spells']}
    place, out = 0, []
    for number in numbers:
        if number not in spells:
            out.append(0)
            continue
        step = spells[number][place]
        place = step[1]
        out.append(step[0])
    return out


def _turn(castables, ap, version, stats=None, **more):
    return _search_best_turn(dict(STATS, **(stats or {})), castables, ap, game_version=version, caster_level=TOP, **more)


def _by_id(castables):
    return {castable.spell_id: castable for castable in castables}


def _without_the_table():
    return mock.patch.object(spell_combo, 'ap_back_for_version', return_value={})


class TheGeneratorCountsOnlyTheApTheCasterSurelyGetsNowTests(SimpleTestCase):

    def test_ap_on_the_caster_at_once_is_counted(self):
        table, left_out = _read(_spell(1, _gives(1)))
        self.assertEqual([1, 1], _given(table, 1, 1))
        self.assertEqual({}, left_out)

    def test_ap_on_the_others_or_on_a_later_turn_is_not(self):
        for effect in (_gives(1, 'g'), _gives(1, 'A'), _gives(1, delay=1)):
            with self.subTest(mask=effect['target_mask'], delay=effect['delay']):
                self.assertIsNone(_read(_spell(1, effect))[0])

    def test_ap_behind_a_draw_is_named_and_not_counted(self):
        table, left_out = _read(_spell(1, _gives(1, random=50), _gives(2, random=50)))
        self.assertIsNone(table)
        self.assertEqual({1: ['chance']}, left_out)

    def test_ap_on_a_test_the_rows_cannot_answer_is_named_and_not_counted(self):
        table, left_out = _read(_spell(1, _gives(1, 'C,T')))
        self.assertIsNone(table)
        self.assertEqual({1: ['condition']}, left_out)

    def test_ap_on_an_event_after_the_cast_is_named_and_not_counted(self):
        table, left_out = _read(_spell(1, _gives(1, triggers='D')))
        self.assertIsNone(table)
        self.assertEqual({1: ['trigger']}, left_out)

    def test_ap_of_a_cast_on_the_caster_is_not_added_to_its_damage_on_an_enemy(self):
        spell = _spell(1, _gives(1, 'c'))
        self.assertEqual([1], _given(_read(spell)[0], 1))
        table, left_out = _read(spell, hits=(1,))
        self.assertIsNone(table)
        self.assertEqual({1: ['cast on the caster']}, left_out)

    def test_ap_on_a_marked_target_needs_an_earlier_cast_to_mark_it(self):
        reader = _spell(1, _effect('#1', FIRST + 9, 1, 'A,E%d' % AIR, 1160), low=1)
        child = _spell(9, _gives(1))
        marker = _spell(2, _marks(AIR), low=1)
        other = _spell(3, _effect('removes the #3 state', 0, 0, 'A', 951, value=AIR), low=1)
        module = _module()
        lookup = {spell['ankama_id']: spell for spell in (reader, child, marker, other)}
        table = module.ClassReader(lookup, module.gd.kinds_by_wording('dofus3'), (reader, marker, other),
                                   {FIRST + 1, FIRST + 2, FIRST + 3}, {}).table()
        self.assertEqual([0, 0, 1, 0, 0], _given(table, 1, 2, 1, 3, 1))

    def test_a_boost_stacks_no_more_than_its_spell_allows(self):
        table, _left_out = _read(_spell(1, _gives(1), max_stack=1))
        self.assertEqual([1, 0], _given(table, 1, 1))

    def test_a_cast_taking_the_boost_off_takes_its_ap_back(self):
        strip = _effect('removes the effects of the #2 spell', 0, 0, 'C', 406, value=FIRST + 1)
        table, _left_out = _read(_spell(1, _gives(2), max_stack=1), _spell(2, strip))
        self.assertEqual([0, 2, -2], _given(table, 2, 1, 2))

    def test_a_critical_face_without_the_ap_makes_it_unsure(self):
        self.assertIsNone(_read(_spell(1, _gives(1), critical=[_marks(AIR, 'C')]))[0])

    def test_ap_lost_on_the_next_turn_is_told_and_costs_this_turn_nothing(self):
        loss = _effect('-#1 to #2 AP', 3, 0, 'C', 168, delay=1, duration=1)
        table, _left_out = _read(_spell(1, _gives(5), loss))
        self.assertEqual([5], _given(table, 1))
        self.assertEqual([3], table['spells'][0]['lost_next_turn'])


    def test_a_state_moved_on_an_event_or_by_a_rune_leaves_no_later_ap_sure(self):
        reader = _spell(1, _effect('#1', FIRST + 9, 1, 'A,E%d' % AIR, 1160), low=1)
        marker = _spell(2, _marks(AIR), low=1)
        takes = _effect('removes the #3 state', 0, 0, 'A', 951, value=AIR)
        rune = _spell(8, takes)
        own = _marks(AIR + 1, 'C', triggers='CDE')
        for name, moving in (
                ('on a trigger', [dict(takes, triggers='D')]),
                ('under a trigger', [_effect('#1', FIRST + 8, 1, 'A', 1160, triggers='D')]),
                ('after a state given on a trigger', [own, _effect('#1', FIRST + 8, 1, 'A,*E%d' % (AIR + 1), 1160)]),
                ('by a rune', [_effect('triggers runes', 0, 0, 'A', 2023)])):
            mover = _spell(3, *moving, low=1)
            layer = _spell(4, _effect('places a rune', FIRST + 8, 1, 'A', 2022), low=1)
            module = _module()
            lookup = {spell['ankama_id']: spell for spell in (reader, _spell(9, _gives(1)), marker, mover, layer, rune)}
            found = module.ClassReader(lookup, module.gd.kinds_by_wording('dofus3'), (reader, marker, mover, layer),
                                       {FIRST + number for number in (1, 2, 3, 4)}, {})
            with self.subTest(moved=name):
                self.assertEqual([0, 1, 0, 0, 0, 0], _given(found.table(), 2, 1, 3, 1, 2, 1))
                self.assertEqual([FIRST + 3], [entry['spell_id'] for entry in found.leaving_unknown()])

    def test_a_boost_asking_for_a_tracked_state_is_marked_out_of_the_casts_without_it(self):
        power = _effect('#1 to #2 power', 150, 0, effect_metadata={
            'category': 0, 'characteristic': 25, 'bonus_type': 1, 'description': {'en': '#1 to #2 power'}})
        giver, boost = (_spell(number, _effect('#1', FIRST + child, 1, 'A,E%d' % AIR, 1160), low=1)
                        for number, child in ((1, 8), (3, 9)))
        marker = _spell(2, _marks(AIR), low=1)
        module = _module()
        lookup = {spell['ankama_id']: spell for spell in (giver, marker, boost, _spell(8, _gives(1)), _spell(9, power))}
        table = module.ClassReader(lookup, module.gd.kinds_by_wording('dofus3'), (giver, marker, boost),
                                   {FIRST + 1, FIRST + 2}, {FIRST + 3: {'pow'}}).table()
        entry = next(entry for entry in table['spells'] if entry['spell_id'] == FIRST + 3)
        self.assertEqual({(): [0, module.BARE], ('target %d' % AIR,): [0]},
                         {tuple(state): [step[0]] + step[2:]
                          for state, step in zip(table['states'], table['steps'][entry['steps'][0]])})

    def test_ap_hanging_on_a_state_its_own_cast_may_move_is_not_sure(self):
        child = _spell(9, _gives(1, 'C,e%d' % AIR))
        for random_share, given in ((0, [1]), (50, [0])):
            giver = _spell(1, _marks(AIR + 1 if not random_share else AIR, 'C', random=random_share),
                           _effect('#1', FIRST + 9, 1, 'C', 1160))
            module = _module()
            table = module.ClassReader({FIRST + 1: giver, FIRST + 9: child}, module.gd.kinds_by_wording('dofus3'),
                                       (giver,), set(), {}).table()
            with self.subTest(random_share=random_share):
                self.assertEqual(given, _given(table, 1))

    def test_a_final_raise_asking_for_a_summon_is_nothing_without_one_and_a_step_per_summon_point(self):
        from chardata.tests import itemscraper_module
        module = itemscraper_module('generate_damage_spells')

        def raises(percent):
            return _effect('#1% final damage', percent, 0, effect_id=1171, effect_metadata={
                'category': 0, 'characteristic': 107, 'bonus_type': 1, 'description': {'en': '#1% final damage'}})

        def scaling(*percents, mask='j,P,F8070'):
            children = [_spell(10 + place, raises(percent)) for place, percent in enumerate(percents)]
            spell = _spell(1, *[_effect('#1', child['ankama_id'], 1, mask, 1160) for child in children])
            return module._sacrifice_scaling(spell, {child['ankama_id']: child for child in children})
        self.assertEqual({'base': 0, 'per_stack': 4, 'max_effective': 10}, scaling(4, 8, 12)['stats']['final'])
        self.assertIsNone(scaling(4))
        self.assertIsNone(scaling(4, 8, mask='C'))
        with self.assertRaises(SystemExit):
            scaling(4, 9)


class TheShippedTablesHoldWhatTheRowsSayTests(SimpleTestCase):

    def test_precipitation_gives_five_and_takes_three_the_turn_after(self):
        for version in VERSIONS:
            castable = _by_id(castable_spells('Iop', TOP, version))[PRECIPITATION]
            with self.subTest(version=version):
                self.assertEqual((2, 5, 1, 3), (castable.cost, ap_back(castable), castable.limit,
                                                castable.ap_lost_next_turn))

    def test_each_cast_gives_what_the_defensive_rows_give_in_the_states_it_needs_alone(self):
        for version in TOLD_VERSIONS:
            for char_class, table in ap_back_for_version(version).items():
                rows = {entry['spell_id']: entry for entry in defense_rows(version)[char_class]}
                cast = _by_id(castable_spells(char_class, TOP, version))
                for entry in table['spells']:
                    given = table['steps'][entry['steps'][-1]][0][0]
                    if not given:
                        continue
                    read = rows[entry['spell_id']]
                    needs = getattr(cast.get(entry['spell_id']), 'needs_states', frozenset())
                    found = [Aim(read['parts'], aim['cast']).at(needs, frozenset())
                             for aim in read['rows'][-1].values()]
                    with self.subTest(version=version, spell=entry['name']):
                        self.assertIn(given, [_ap_of(view) for view in found])

    def test_what_is_not_counted_is_named_with_its_reason(self):
        from fashionistapulp import dofus_constants, dofus_constants_beta, dofus_constants_dofus2
        for tables in (dofus_constants, dofus_constants_beta, dofus_constants_dofus2):
            named = {(char_class, entry['name']): entry['why']
                     for char_class, entries in tables.AP_BACK_NOT_COUNTED.items() for entry in entries}
            with self.subTest(tables=tables.__name__):
                self.assertEqual(['cast on the caster', 'chance'], named[('Ecaflip', 'Heads or Tails')])
                self.assertEqual(['cast on the caster'], named[('Foggernaut', 'Tide')])
                self.assertEqual(['condition'], named[('Xelor', 'Frostbite')])
                # The Dofus 3 one is told by the state the caster is in
                self.assertEqual(['state'] if tables is dofus_constants_dofus2 else None,
                                 named.get(('Pandawa', 'Blow-Out')))

    def test_each_cast_leaving_a_state_unsure_is_named_with_why(self):
        from fashionistapulp import dofus_constants, dofus_constants_beta, dofus_constants_dofus2
        runes = {'Runification', 'Manifestation', 'Runic Overcharge', 'Runic Repulsion', 'Elemental Shield'}
        for tables, more in ((dofus_constants, {'Runic Prism', 'Sublimation', 'Supernova'}),
                             (dofus_constants_beta, {'Runic Prism', 'Sublimation', 'Supernova'}),
                             (dofus_constants_dofus2, {'Elemental Trap', 'Runic Treatment'})):
            named = {entry['name'] for entry in tables.AP_BACK_STATES_UNSURE['Huppermage']
                     if 'trigger' in entry['states']}
            with self.subTest(tables=tables.__name__):
                self.assertEqual(runes | more, named)

    def test_the_rogue_bombs_and_the_casts_setting_them_off_are_named(self):
        from fashionistapulp import dofus_constants, dofus_constants_beta, dofus_constants_dofus2
        detonator, fuze, sticky_bomb = 13432, 13470, 13479
        bombs = {spell_id: {'trigger': [665]} for spell_id in (
            13444, 13435, 13436, 13491, 13441, 13471, 13474, 13478, 13486, 13484, sticky_bomb)}
        with_bombs = {**bombs, detonator: {'condition': [3523], 'trigger': [665]},
                      fuze: {'condition': [3522], 'trigger': [665]}}
        dofus2 = {detonator: {'condition': [3523]}, fuze: {'condition': [3522]}, sticky_bomb: {'trigger': [665]}}
        for tables, unsure in ((dofus_constants, with_bombs), (dofus_constants_beta, with_bombs),
                               (dofus_constants_dofus2, dofus2)):
            with self.subTest(tables=tables.__name__):
                self.assertEqual({detonator: ['condition'], fuze: ['condition']},
                                 {entry['spell_id']: entry['why'] for entry in tables.AP_BACK_NOT_COUNTED['Rogue']})
                self.assertEqual(unsure, {entry['spell_id']: entry['states']
                                          for entry in tables.AP_BACK_STATES_UNSURE['Rogue']})

    def test_touch_gives_the_ap_of_its_own_rows(self):
        from chardata.spell_buffs import touch_spell_module
        for version in ('touch', 'touchbeta'):
            with self.subTest(version=version):
                self.assertEqual({'Iop', 'Masqueraider', 'Pandawa', 'Xelor'}, set(ap_back_for_version(version)))
                self.assertIs(touch_spell_module(version).TOUCH_AP_BACK['Iop']['spells'],
                              ap_back_for_version(version)['Iop']['spells'])

    def test_retro_reads_no_ap_table(self):
        for version in ('retro', 'retrobeta'):
            with self.subTest(version=version):
                self.assertEqual({}, ap_back_for_version(version))


def _ap_of(view):
    return view.ap + sum(boost['min'] for boost in view.boosts if boost['stat'] == 'ap')


class TheTurnSpendsTheApItsCastsGiveTests(SimpleTestCase):

    def test_precipitation_comes_first_and_the_casts_after_it_spend_three_ap_more(self):
        for version in VERSIONS:
            spells = castable_spells('Iop', TOP, version)
            with _without_the_table():
                plain = castable_spells('Iop', TOP, version)
            for ap in (6, 8, 11):
                total, order = _turn(spells, ap, version)
                with self.subTest(version=version, ap=ap):
                    self.assertEqual('Precipitation', order[0][0])
                    self.assertEqual(1, [name for name, _damage in order].count('Precipitation'))
                    self.assertAlmostEqual(_turn(plain, ap + 3, version)[0], total)
                    self.assertGreater(total, _turn(plain, ap, version)[0])

    def test_a_cast_dearer_than_the_ap_of_the_turn_is_reached_through_the_ap_given(self):
        for version in VERSIONS:
            spells = _by_id(castable_spells('Iop', TOP, version))
            dear = next(spell for spell in spells.values() if spell.cost == 5 and spell.alternatives)
            _total, order = _turn([dear, spells[PRECIPITATION]], 2, version)
            with self.subTest(version=version):
                self.assertEqual(['Precipitation', dear.name], [name for name, _damage in order])

    def test_an_ap_cast_that_changes_nothing_is_left_out(self):
        for version in VERSIONS:
            spells = _by_id(castable_spells('Iop', TOP, version))
            hit = next(spell for spell in spells.values() if spell.limit == 1 and spell.alternatives)
            _total, order = _turn([spells[PRECIPITATION], hit], 10, version)
            with self.subTest(version=version):
                self.assertEqual([hit.name], [name for name, _damage in order])

    def test_bestial_pact_raises_no_damage_without_a_summon_and_is_not_cast_for_it(self):
        for version in ('dofus3', 'beta'):
            spells = castable_spells('Osamodas', TOP, version)
            with _without_the_table():
                plain = castable_spells('Osamodas', TOP, version)
            for ap in (8, 12):
                total, order = _turn(spells, ap, version)
                with self.subTest(version=version, ap=ap):
                    self.assertNotIn('Bestial Pact', [name for name, _damage in order])
                    self.assertAlmostEqual(_turn(plain, ap, version)[0], total)

    def test_bestial_pact_raises_three_percent_per_summon_point_it_sacrifices(self):
        for version in ('dofus3', 'beta'):
            spell = next(spell for spell in spell_combo.get_damage_spells_for_version(version)['Osamodas']
                         if spell.spell_id == BESTIAL_PACT)
            for stat in ('final', 'finalheals'):
                with self.subTest(version=version, stat=stat):
                    self.assertEqual([0, 3, 6, 9, 30], [_buff_value(spell.buff_scaling, stat, stacks, 9)
                                                        for stacks in (1, 2, 3, 4, spell.stacks)])

    def test_tribute_gives_ap_only_on_a_target_an_earlier_cast_left_in_the_air_state(self):
        for version in ('dofus3', 'beta'):
            spells = castable_spells('Huppermage', TOP, version)
            for before, given in (((), 0), (('Storm',), 0), (('Hurricane',), 1), (('Volcano',), 0),
                                  (('Volcano', 'Elemental Cycle'), 1), (('Hurricane', 'Volcano'), 0)):
                order = [(name, 0) for name in before + ('Tribute',)]
                with self.subTest(version=version, before=before):
                    self.assertEqual(given, ap_back_by_cast(spells, order)[-1])

    def test_tribute_and_contribution_raise_power_only_on_a_target_left_in_the_water_state(self):
        for version, casts in (('dofus3', ('Tribute', 'Contribution')), ('beta', ('Tribute', 'Contribution')),
                               ('dofus2', ('Tribute', 'Contribution'))):
            spells = castable_spells('Huppermage', TOP, version)
            for cast in casts:
                self.assertEqual({'pow': 150}, _by_name(spells)[cast].buff_deltas(1))
                for before, raised in (((), False), (('Hurricane',), False), (('Stalactite',), True),
                                       (('Volcano', 'Stalactite'), False),
                                       (('Stalactite', 'Runic Overcharge'), False)):
                    order = [(name, 0) for name in before + (cast,)]
                    with self.subTest(version=version, cast=cast, before=before):
                        self.assertEqual({'pow': 150} if raised else {},
                                         counter_views_by_cast(spells, order)[-1][0].buff_deltas(1))

    def test_no_ap_is_sure_once_a_trigger_or_a_rune_may_have_moved_the_state(self):
        for version in ('dofus3', 'beta'):
            spells = castable_spells('Huppermage', TOP, version)
            for moving, given in ((None, [0, 1, 1]), ('Supernova', [0, 0, 0, 0]), ('Runification', [0, 0, 0, 0]),
                                  ('Runic Overcharge', [0, 0, 0, 0])):
                names = ['Breach', moving, 'Quadramental Current', 'Tribute']
                order = [(name, 0) for name in names if name]
                with self.subTest(version=version, moving=moving):
                    self.assertEqual(given, ap_back_by_cast(spells, order))

    def test_the_turn_counts_no_ap_past_a_supernova(self):
        stats = {'str': 1000, 'cha': 200, 'int': 100, 'agi': 100}
        for version in ('dofus3', 'beta'):
            # With Telluric Lances the best turn needs no Supernova
            spells = [_without_elements(spell) for spell in castable_spells('Huppermage', TOP, version)
                      if spell.name != 'Telluric Lances']
            names = [name for name, _damage in _turn(spells, 12, version, stats)[1]]
            gains = ap_back_by_cast(spells, [(name, 0) for name in names])
            with self.subTest(version=version, names=names):
                self.assertIn('Supernova', names)
                self.assertFalse(any(gains[names.index('Supernova'):]))

    def test_the_damage_of_each_cast_follows_from_the_casts_before_it(self):
        for version, char_class in (('dofus3', 'Huppermage'), ('beta', 'Huppermage'), ('dofus3', 'Osamodas')):
            spells = [_without_elements(spell) for spell in castable_spells(char_class, TOP, version)
                      if not _read_apart(spell)]
            for ap in (6, 8, 9):
                total, order = _turn(spells, ap, version)
                with self.subTest(version=version, char_class=char_class, ap=ap):
                    self.assertAlmostEqual(total, _replayed(spells, order, version))

    def test_no_cast_goes_past_its_limit_or_the_ap_at_hand(self):
        for version in TOLD_VERSIONS:
            for char_class in ap_back_for_version(version):
                spells = castable_spells(char_class, TOP, version)
                by_name = _by_name(spells)
                for ap in (5, 8):
                    _total, order = _turn(spells, ap, version)
                    left, times = ap, {}
                    for (name, _damage), given in zip(order, ap_back_by_cast(spells, order)):
                        times[name] = times.get(name, 0) + 1
                        left -= by_name[name].cost
                        with self.subTest(version=version, char_class=char_class, ap=ap, cast=name):
                            self.assertGreaterEqual(left, 0)
                            self.assertLessEqual(times[name], by_name[name].limit or times[name])
                        left += given

    def test_the_turn_is_the_best_of_every_order_of_casts(self):
        draw = random.Random(20261217)
        given = 0
        for trial in range(24):
            version = draw.choice(VERSIONS)
            char_class = draw.choice([name for name in ('Iop', 'Osamodas', 'Huppermage', 'Huppermage')
                                      if name in ap_back_for_version(version)])
            spells = [_without_elements(spell) for spell in castable_spells(char_class, TOP, version)
                      if not _read_apart(spell)]
            givers = [spell for spell in spells if ap_back(spell) or getattr(spell, 'ap_steps', None)]
            others = [spell for spell in spells if spell not in givers]
            few = draw.sample(givers, min(len(givers), 3)) + draw.sample(others, min(len(others), 2))
            tribute = _by_id(spells).get(TRIBUTE)
            if tribute is not None and tribute not in few:
                few[0] = tribute
            ap = draw.randint(2, 7)
            total, order = _turn(few, ap, version)
            given += any(ap_back_by_cast(few, order))
            with self.subTest(trial=trial, version=version, spells=[spell.name for spell in few], ap=ap):
                self.assertAlmostEqual(_every_order(few, ap, version), total)
        self.assertGreater(given, 5)


def _by_name(castables):
    return {castable.name: castable for castable in castables}


def _read_apart(spell):
    """Whether something else than rows, boosts and AP makes the cast."""
    return (spell.taken or spell.late_by_effect or getattr(spell, 'recasts', None)
            or getattr(spell, 'hp_share', None) or getattr(spell, 'state_view', None)
            or getattr(spell, 'cost_growth', 0))


def _without_elements(spell):
    """The cast leaving no elemental state, which the replay here does not follow."""
    bare = copy.copy(spell)
    vars(bare).pop('elements', None)
    return bare


def _one_cast(castable, count, version):
    """The damage of a cast once these casts of boosts {castable: times} stand."""
    stats = dict(STATS)
    for other, times in count.items():
        for stat, value in other.buff_deltas(times).items():
            stats[stat] = stats.get(stat, 0) + value
    alone = copy.copy(castable)
    vars(alone).pop('ap_steps', None)
    vars(alone).pop('ap_gain', None)
    return _search_best_turn(stats, [alone], alone.cost, game_version=version, caster_level=TOP)[0]


def _replayed(spells, order, version):
    total, standing = 0.0, {}
    for (name, _damage), (cast, _at) in zip(order, counter_views_by_cast(spells, order)):
        total += _one_cast(cast, standing, version)
        if cast.buffs:
            castable = _by_name(spells)[name]
            standing[castable] = standing.get(castable, 0) + 1
    return total


def _every_order(spells, ap, version):
    from chardata.spell_combo import variant_of
    worth = {}

    def walk(order, left, best):
        for spell in spells:
            times = order.count(spell.name)
            variant = variant_of(version, spell.spell_id)
            if (spell.cost > left or spell.limit and times >= spell.limit
                    or variant is not None and any(
                        name != spell.name and variant_of(version, _by_name(spells)[name].spell_id) == variant
                        for name in order)):
                continue
            longer = order + [spell.name]
            pairs = [(name, 0) for name in longer]
            casts = counter_views_by_cast(spells, pairs)
            standing = {}
            for name, (cast, _at) in zip(order, casts):
                if cast.buffs:
                    castable = _by_name(spells)[name]
                    standing[castable] = standing.get(castable, 0) + 1
            key = (spell.name, tuple(sorted((other.name, times) for other, times in standing.items())))
            if key not in worth:
                worth[key] = _one_cast(casts[-1][0], standing, version)
            gained = worth[key]
            best = max(best, gained + walk(longer, left - spell.cost + ap_back_by_cast(spells, pairs)[-1], 0.0))
        return best
    return walk([], ap, 0.0)


class NothingKeepsATurnOfTheRuleBeforeTests(SimpleTestCase):

    def test_the_turn_key_reads_the_ap_a_cast_gives(self):
        for char_class in ('Iop', 'Huppermage'):
            spells = castable_spells(char_class, TOP, 'dofus3')
            keys = set()
            for take_off in (False, True):
                if take_off:
                    for spell in spells:
                        vars(spell).pop('ap_gain', None)
                        vars(spell).pop('ap_steps', None)
                keys.add(_turn_key(STATS, spells, 10, False, {}, 'dofus3', False, TOP))
            with self.subTest(char_class=char_class):
                self.assertEqual(2, len(keys))

    def test_the_inputs_of_the_default_elements_move_for_the_classes_whose_turn_does(self):
        for version, moved in (('dofus3', {'Iop', 'Osamodas', 'Huppermage'}), ('dofus2', {'Iop', 'Huppermage'}),
                               ('touch', {'Iop'}), ('touchbeta', {'Iop'}), ('retro', set())):
            found = set()
            for char_class in ('Iop', 'Osamodas', 'Huppermage', 'Ecaflip', 'Cra'):
                if char_class not in spell_combo.get_damage_spells_for_version(version):
                    continue
                now = defaults.inputs_fingerprint(version, char_class)
                with _without_the_table():
                    before = defaults.inputs_fingerprint(version, char_class)
                if now != before:
                    found.add(char_class)
            with self.subTest(version=version):
                self.assertEqual(moved, found)


    def test_the_inputs_of_the_default_elements_read_the_ap_a_state_decides(self):
        spells = castable_spells('Huppermage', TOP, 'dofus3')
        bare = [copy.copy(spell) for spell in spells]
        for spell in bare:
            vars(spell).pop('ap_steps', None)
        found = set()
        for listed in (spells, bare):
            with mock.patch.object(defaults, 'castable_spells', return_value=listed):
                found.add(defaults.inputs_fingerprint('dofus3', 'Huppermage'))
        self.assertEqual(2, len(found))

    def test_weapon_hits_read_before_the_rule_are_read_again_for_the_classes_it_reads(self):
        solution = SimpleNamespace(item_list=[], input=None, get_stats_total=dict)
        for char_class, moved in (('Iop', True), ('Pandawa', True), ('Sacrier', False), ('Cra', False)):
            char = SimpleNamespace(char_class=char_class, level=TOP, weapon_forge='')
            with mock.patch.object(solution_scores, 'turn_reach', return_value='mixed'), \
                    mock.patch.object(solution_scores, 'turn_distance', return_value=1):
                now = solution_scores._weapon_hits_key(char, solution, {}, 'dofus3')
                with mock.patch.object(solution_scores, 'ap_back_for_version', return_value={}), \
                        mock.patch.object(solution_scores, 'caster_gauge', return_value=None):
                    before = solution_scores._weapon_hits_key(char, solution, {}, 'dofus3')
            with self.subTest(char_class=char_class):
                self.assertEqual(moved, now != before)

    def test_the_weapon_is_not_swung_under_the_power_a_tribute_left_for_its_ap(self):
        reader = weapon_terms.TurnReader.__new__(weapon_terms.TurnReader)
        reader.stats = dict(STATS)
        reader.spells = castable_spells('Huppermage', TOP, 'dofus3')
        self.assertEqual(STATS['pow'] + 150, reader._buffed([('Stalactite', 0), ('Tribute', 0)])['pow'])
        self.assertEqual(STATS['pow'], reader._buffed([('Hurricane', 0), ('Tribute', 0)])['pow'])
        self.assertEqual(STATS['pow'], reader._buffed([('Tribute', 0)])['pow'])

    def test_a_weapon_dearer_than_the_turn_is_paid_by_the_ap_given_back(self):
        from fashionistapulp.structure import get_structure, set_current_game_version
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        stats = dict(STATS, perweadam=400)
        weapon = weapon_terms.weapon_swing(get_structure('dofus3').get_item_by_id(CHAOTIC_SCYTHE), stats)
        ap = weapon.cost - 1
        paid = weapon_terms.TurnReader(stats, castable_spells('Iop', TOP, 'dofus3'), ap, 'dofus3', TOP)
        self.assertEqual(1, paid.swing_counts(weapon))
        self.assertGreater(paid.lower_gain(weapon), 0)
        self.assertLessEqual(paid.lower_gain(weapon), paid.gain(weapon) + 1e-6)
        unpaid = weapon_terms.TurnReader(stats, castable_spells('Cra', TOP, 'dofus3'), ap, 'dofus3', TOP)
        self.assertEqual((0, 0, 0), (unpaid.swing_counts(weapon), unpaid.lower_gain(weapon), unpaid.gain(weapon)))


class ThePanelSaysTheApACastGivesTests(SimpleTestCase):

    def test_precipitation_says_the_ap_it_gives_and_the_ap_it_takes_next_turn(self):
        castable = _by_id(castable_spells('Iop', TOP, 'dofus3'))[PRECIPITATION]
        notes = {}
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with translation.override(language):
                notes[language] = _with_ap_back_note('', castable, 5)
                with self.subTest(language=language):
                    self.assertRegex(notes[language], r'2 (AP|PA)\b.*\b5\b.*3 (AP|PA)')
                    self.assertNotIn('ellaura', notes[language])
        self.assertEqual(len(notes), len(set(notes.values())))

    def test_a_cast_held_by_its_limit_says_so_when_the_ap_given_would_pay_one_more(self):
        castable = _by_id(castable_spells('Iop', TOP, 'dofus3'))[PRECIPITATION]
        self.assertIn(0, _limit_notes([castable], [(castable.name, 0)], {castable.name: 1}, 2))


class TheSpellsPageFooterAddsUpItsCastsTests(SimpleTestCase):

    def _footer(self, combo):
        source = get_template('chardata/spells.html').template.source
        span = re.search(r'<span class="best-combo-ap-note">.*?</span>', source, re.S).group(0)
        return re.sub(r'<[^>]+>', '', Template('{% load i18n %}' + span).render(Context({'best_combo': combo})))

    def _script_text(self, combo):
        source = get_template('chardata/spells.html').template.source
        panel = {name: Template('{% load i18n %}' + re.search(r'data-' + name + r'="(\{% blocktrans.*?\{% endblocktrans %\})"', source).group(1)).render(
            Context({})) for name in ('ap-note', 'ap-note-back', 'ap-note-back-one')}
        back = combo['ap_given_back']
        text = panel['ap-note-back-one' if back == 1 else 'ap-note-back' if back else 'ap-note']
        return (text.replace('__used__', str(combo['ap_used'])).replace('__available__', str(combo['ap_available']))
                .replace('__back__', str(combo['ap_given_back'])))

    def test_a_turn_with_ap_given_back_adds_up_the_casts_and_says_what_the_spells_gave(self):
        combo = {'ap_used': 17, 'ap_available': 12, 'ap_given_back': 5}
        with translation.override('fr'):
            self.assertEqual('17 PA dépensés, avec 12 au départ et 5 rendus par les sorts.', self._footer(combo))
            self.assertEqual('17 PA dépensés, avec 12 au départ et 5 rendus par les sorts.', self._script_text(combo))

    def test_one_ap_given_back_is_said_in_the_singular(self):
        combo = {'ap_used': 13, 'ap_available': 12, 'ap_given_back': 1}
        with translation.override('fr'):
            self.assertEqual('13 PA dépensés, avec 12 au départ et 1 rendu par les sorts.', self._footer(combo))
            self.assertEqual('13 PA dépensés, avec 12 au départ et 1 rendu par les sorts.', self._script_text(combo))

    def test_a_turn_without_ap_given_back_keeps_its_sentence(self):
        combo = {'ap_used': 12, 'ap_available': 12, 'ap_given_back': 0}
        with translation.override('fr'):
            self.assertEqual('12 PA utilisés sur 12.', self._footer(combo))
            self.assertEqual('12 PA utilisés sur 12.', self._script_text(combo))
