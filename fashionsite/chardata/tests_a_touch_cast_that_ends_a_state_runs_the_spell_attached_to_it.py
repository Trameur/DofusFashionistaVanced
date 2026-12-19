# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On Dofus Touch the spell attached to a state plays when the state is put and when it is taken off, and no weapon is swung in a state that forbids it."""
import copy
import random
from types import SimpleNamespace

from django.test import SimpleTestCase

from chardata.defense_turn import best_defensive_turn
from chardata.spell_buffs import touch_spell_module
from chardata.spell_combo import (Castable, WeaponCastable, _search_best_turn, ap_back_by_cast, castable_spells,
                                  states_without_weapon)
from chardata.tests import itemscraper_module
from chardata.tests_a_turn_spends_the_ap_its_casts_surely_give import STATS, TOP, _by_id, _read_apart, _turn
from fashionistapulp.dofus_constants import NEUTRAL, BaseDamage, Effects, Spell

TOUCH_VERSIONS = ('touch', 'touchbeta')
DRUNK = 1
PICOLE, RIBOTE, SHAKE, ABSINTHE, PROHIBITION, GNOLE, PANDATAK = 7001, 7055, 7023, 7029, 7019, 7017, 7039
STATE, ATTACHED, RUN_ON_LEAVING = 5, 90, 91
PUTS, TAKES, FLIPS, NEEDS = 1, 2, 3, 4
IOP_BREED = '8'

WORDINGS = {792: '#1', 950: '#3 state', 951: 'Removes the #3 state'}


def _row(effect, low=0, high=0, value=0, mask='C', triggers='I', duration=0):
    return {'effectId': effect, 'diceNum': low, 'diceSide': high, 'value': value, 'targetMask': mask,
            'triggers': triggers, 'duration': duration, 'delay': 0, 'random': 0, 'rawZone': 'P'}


def _puts(attached=ATTACHED, mask='C,e%d' % STATE):
    return _row(950, attached, 1, STATE, mask, duration=-1)


def _takes(mask='C'):
    return _row(951, value=STATE, mask=mask)


LEAVING = {ATTACHED: ([_row(792, RUN_ON_LEAVING, 1, triggers='Eo%d' % STATE, duration=-1)], {}),
           RUN_ON_LEAVING: ([_row(120, 2, duration=1)], {})}


def _ap_back(book, beside=LEAVING):
    """({spell id: its entry}, the steps) read from invented raw tables, None for no table."""
    rows = itemscraper_module('touch_spell_rows')
    spells, levels = {}, {}
    for number, (effects, fields) in {**beside, **book}.items():
        spells[str(number)] = {'id': number, 'nameId': 'Invented %d' % number, 'spellLevels': [number]}
        levels[str(number)] = dict({'spellId': number, 'apCost': 3, 'range': 0, 'minRange': 0, 'maxCastPerTurn': 2,
                                    'minPlayerLevel': 1, 'effects': effects, 'criticalEffect': []}, **fields)
    effects = {str(number): {'id': number, 'descriptionId': text, 'characteristic': 0, 'category': 0}
               for number, text in {**WORDINGS, **rows.AP_WORDINGS}.items()}
    tables = {('Effects', 'en'): effects, ('Spells', 'fr'): spells, ('SpellLevels', 'fr'): levels,
              ('SpellStates', 'fr'): {str(STATE): {'preventsFight': True}},
              ('Breeds', 'fr'): {IOP_BREED: {'breedSpellsId': sorted(book)}}}
    found = rows.ap_back('touch', tables, {}, {'Iop': []})[0].get('Iop')
    return found and ({entry['spell_id']: entry for entry in found['spells']}, found['steps'])


def _weapon(cost=4):
    return WeaponCastable(SimpleNamespace(
        name='Invented sword', ap=cost, uses_per_turn=1, crit_chance=0, element_maged=None,
        non_crit_hits={NEUTRAL: [BaseDamage(200, 210, 'earth')]}, crit_hits={}))


def _invented(name, cost, power=0, limit=1, **states):
    effects = Effects([['%d-%d' % (power, power)]] if power else [], None, ['earth'] if power else [])
    return Castable(Spell(name, [1], effects, casting={'ap': [cost], 'per_turn': [limit]}, spell_id=None,
                          caster_states={key: [[found]] for key, found in states.items()}), 0, False)


def _names(order):
    return [name for name, _damage in order]


class TheReaderFollowsTheSpellAttachedToAStateTests(SimpleTestCase):

    def test_each_cast_that_takes_the_state_off_gives_the_ap_waiting_for_it_to_be_left(self):
        entries, steps = _ap_back({PUTS: ([_puts()], {'statesForbidden': [STATE]}),
                                   TAKES: ([_takes()], {'statesRequired': [STATE]})})
        self.assertEqual({2}, {step[0] for step in steps[entries[TAKES]['steps'][0]]})
        self.assertNotIn(PUTS, entries)
        self.assertEqual({'needs': [[STATE]], 'takes': [[STATE]]}, entries[TAKES]['caster_states'])

    def test_a_cast_that_puts_the_state_or_takes_it_off_gives_the_ap_the_second_time_only(self):
        entries, steps = _ap_back({FLIPS: ([_puts(), _takes('C,E%d' % STATE)], {})})
        first, then = steps[entries[FLIPS]['steps'][0]]
        self.assertEqual([0, 2, 0], [first[0], then[0], then[1]])
        self.assertEqual({'flips': [[STATE]]}, entries[FLIPS]['caster_states'])

    def test_a_cast_made_in_the_state_shows_the_turn_stands_in_it(self):
        book = {FLIPS: ([_puts(), _takes('C,E%d' % STATE)], {}), NEEDS: ([], {'statesRequired': [STATE]})}
        self.assertEqual({FLIPS}, set(_ap_back(book)[0]))

    def test_the_ap_of_an_attached_spell_at_once_comes_when_the_state_is_put_and_not_while_it_stands(self):
        entries, steps = _ap_back({PUTS: ([_puts()], {})}, {ATTACHED: ([_row(120, 1, duration=1)], {})})
        first, then = steps[entries[PUTS]['steps'][0]]
        self.assertEqual([1, 0], [first[0], then[0]])

    def test_a_state_with_nothing_attached_gives_no_ap(self):
        book = {PUTS: ([_puts(0)], {}), TAKES: ([_takes()], {'statesRequired': [STATE]})}
        self.assertIsNone(_ap_back(book))

    def test_a_state_left_through_two_attached_spells_stops_the_run(self):
        other = {**LEAVING, 92: LEAVING[ATTACHED]}
        with self.assertRaisesRegex(SystemExit, 'several attached spells'):
            _ap_back({PUTS: ([_puts()], {}), TAKES: ([_takes()], {}), FLIPS: ([_puts(92)], {})}, other)


class LeavingDrunkGivesTwoApTests(SimpleTestCase):

    def test_each_spell_that_ends_drunk_gives_two_ap_and_picole_only_once_drunk(self):
        for version in TOUCH_VERSIONS:
            spells = _by_id(castable_spells('Pandawa', TOP, version))
            for number in (RIBOTE, ABSINTHE, PROHIBITION):
                with self.subTest(version=version, spell=number):
                    self.assertEqual({2}, {step[0] for step in spells[number].ap_steps})
            order = [(spells[number].name, 0.0) for number in (PICOLE, PICOLE, SHAKE, ABSINTHE)]
            self.assertEqual([0, 2, 0, 2], ap_back_by_cast(spells.values(), order))

    def test_the_turn_leaves_drunk_several_times_and_spends_what_each_time_gives(self):
        for version in TOUCH_VERSIONS:
            few = [_by_id(castable_spells('Pandawa', TOP, version))[number]
                   for number in (RIBOTE, SHAKE, ABSINTHE, PANDATAK)]
            _total, order = _turn(few, 8, version)
            costs = {spell.name: spell.cost for spell in few}
            with self.subTest(version=version):
                self.assertEqual(['Ribote', 'Shaké', 'Absinthe', 'Pandatak'], _names(order))
                self.assertEqual([12, 4], [sum(costs[name] for name in _names(order)),
                                           sum(ap_back_by_cast(few, order))])

    def test_the_defensive_turn_spends_the_same_ap(self):
        stats = dict(STATS, hp=3000, vit=2000)
        for version in TOUCH_VERSIONS:
            turn = best_defensive_turn(stats, 'Pandawa', TOP, version, 9)
            given = {cast['spell']: cast['ap_back'] for cast in turn['casts']}
            with self.subTest(version=version):
                self.assertEqual(2, given['Picole'])
                self.assertGreater(sum(cast['ap'] for cast in turn['casts']), 9)


class NoWeaponIsSwungInAStateThatForbidsItTests(SimpleTestCase):

    def test_the_client_names_drunk_among_the_states_without_weapon(self):
        for version in TOUCH_VERSIONS:
            self.assertIn(DRUNK, touch_spell_module(version).TOUCH_STATES_WITHOUT_WEAPON)
        for version in ('dofus3', 'beta', 'dofus2', 'retro', None):
            self.assertEqual(frozenset(), states_without_weapon(version))

    def test_a_weapon_waits_for_the_cast_that_ends_the_state_the_turn_began_in(self):
        for version in TOUCH_VERSIONS:
            ribote = _by_id(castable_spells('Pandawa', TOP, version))[RIBOTE]
            weapon = _weapon()
            with self.subTest(version=version):
                _total, order = _turn([weapon, ribote], 4, version)
                self.assertEqual(['Ribote', weapon.name], _names(order))

    def test_a_weapon_is_swung_before_the_state_or_after_it_and_never_in_it(self):
        weapon = _weapon(2)
        puts = _invented('Puts', 2, 10, gives=DRUNK)
        takes = _invented('Takes', 2, 10, needs=DRUNK, takes=DRUNK)
        needs = _invented('Needs', 2, 900, needs=DRUNK)
        for spells, ap, wanted in (([puts, weapon], 4, {(weapon.name, 'Puts')}),
                                   ([needs, weapon], 4, {('Needs',)}),
                                   ([needs, takes, weapon], 6, {('Needs', 'Takes', weapon.name)})):
            _total, order = _turn(spells, ap, 'touch')
            with self.subTest(spells=[spell.name for spell in spells]):
                self.assertIn(tuple(_names(order)), wanted)

    def test_a_flipped_state_is_put_when_it_is_off_and_off_when_it_is_put(self):
        weapon = _weapon(2)
        flips = _invented('Flips', 1, 0, 2, flips=DRUNK)
        needs = _invented('Needs', 2, 900, needs=DRUNK)
        forbids = _invented('Forbids', 2, 900, forbids=DRUNK)
        _total, order = _turn([flips, needs, forbids, weapon], 7, 'touch')
        self.assertEqual({'Flips', 'Needs', 'Forbids', weapon.name}, set(_names(order)))

        def legal(held):
            for name in _names(order):
                if {'Needs': not held, 'Forbids': held, weapon.name: held}.get(name):
                    return False
                held ^= name == 'Flips'
            return True

        self.assertTrue(legal(False) or legal(True))

    def test_a_weapon_is_not_barred_by_a_state_that_allows_it(self):
        weapon = _weapon(2)
        _total, order = _turn([_invented('Needs', 2, 900, needs=208), weapon], 4, 'touch')
        self.assertEqual({'Needs', weapon.name}, set(_names(order)))


class ThePandawaTurnIsTheBestOfEveryOrderTests(SimpleTestCase):

    def _every_order(self, spells, ap, version, level):
        """The best of every order, whichever of the two starts it is legal from; AP counted is what both starts left open give."""
        worth = {}

        def alone(spell, before, lit):
            stacks = tuple(sorted((other.name, count) for other, count in before.items() if other.buffs))
            if (spell.name, stacks, lit) not in worth:
                buffed = dict(STATS, final=10 * lit)
                for other, count in before.items():
                    for stat, value in other.buff_deltas(min(count, other.stacks)).items():
                        buffed[stat] = buffed.get(stat, 0) + value
                one = copy.copy(spell)
                one.__dict__.pop('ap_steps', None)
                worth[spell.name, stacks, lit] = _search_best_turn(buffed, [one], one.cost, game_version=version,
                                                              caster_level=level)[0]
            return worth[spell.name, stacks, lit]

        def walk(order, spent, drunk, lit, readings):
            best = 0.0
            left = ap - spent + min(gained for _drunk, gained in readings)
            for spell in spells:
                made = sum(other is spell for other in order)
                needs = DRUNK in getattr(spell, 'needs_states', ())
                forbids = DRUNK in getattr(spell, 'forbids_states', ()) or not spell.is_spell
                if spell.cost > left or spell.limit and made >= spell.limit or needs and not drunk or forbids and drunk:
                    continue
                number = spell.spell_id

                def after(held):
                    if number in (RIBOTE, ABSINTHE, PROHIBITION) or number == PICOLE and held:
                        return False, 2 * held
                    return held or number == PICOLE or DRUNK in getattr(spell, 'gives_states', ()), 0

                kept = {(after(held)[0], gained + after(held)[1]) for held, gained in readings if held or not needs}
                before = {other: sum(one is other for one in order) for other in order}
                then = after(drunk)[0]
                best = max(best, alone(spell, before, lit) + walk(
                    order + [spell], spent + spell.cost, then, then and (lit or not drunk), kept))
            return best

        starts = [(False, {(False, 0)})]
        if any(DRUNK in getattr(spell, 'needs_states', ()) for spell in spells):
            starts.append((True, {(False, 0), (True, 0)}))
        return max(walk([], 0, drunk, False, readings) for drunk, readings in starts)

    def test_with_and_without_a_weapon_at_three_levels(self):
        draw = random.Random(20261219)
        given = swung = 0
        for trial in range(24):
            version, level = draw.choice(TOUCH_VERSIONS), draw.choice((100, 150, TOP))
            spells = [spell for spell in castable_spells('Pandawa', level, version) if not _read_apart(spell)]
            few = draw.sample(spells, 4) + ([_weapon(draw.choice((3, 4)))] if trial % 2 else [])
            ap = draw.randint(4, 8)
            total, order = _turn(few, ap, version) if level == TOP else _search_best_turn(
                dict(STATS), few, ap, game_version=version, caster_level=level)
            given += any(ap_back_by_cast(few, order))
            swung += 'Invented sword' in _names(order)
            with self.subTest(trial=trial, version=version, level=level, ap=ap, spells=[spell.name for spell in few]):
                self.assertAlmostEqual(self._every_order(few, ap, version, level), total)
        self.assertGreater(given, 8)
        self.assertGreater(swung, 4)
