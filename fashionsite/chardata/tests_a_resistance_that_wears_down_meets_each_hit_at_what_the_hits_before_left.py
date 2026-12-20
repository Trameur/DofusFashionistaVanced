# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A lasting resistance that loses some % at each hit in an element is replayed hit by hit: a hit lands first, then wears it."""
import itertools
import math
import random
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import attackers, defense_turn, duels, protections, spell_combo, wearing
from chardata.targets import ELEMENTS, build_target, read_target
from chardata.tests import itemscraper_module
from chardata.tests_a_duel_reads_the_same_function_both_ways import BUILDS, _stats, fake_build, turn_patches
from chardata.tests_a_lasting_protection_saves_the_same_casts_difference import (ALL_PERCENT, CLASS, entry, found,
                                                                                 total, under)
from chardata.tests_a_monster_turn_on_a_build_matches_a_brute_force import (CRIT_FLAT, FLAT, PERCENT, STATS, row,
                                                                            spell, target)
from fashionistapulp.combat.mitigation import expected_hit, percent_resisted, percent_stage
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.dofus_constants import EARTH, FIRE, calculate_damage
from fashionistapulp.structure import set_current_game_version

CAP = 50
HELD = dict(ALL_PERCENT, min=25, max=25)
NAMED = {1: EARTH, 2: FIRE}


def wears(element, points=5, hits=5, **changes):
    return dict({'kind': 'resist_percent_lost', 'effect_id': 215, 'min': points, 'max': points, 'against': element,
                 'worn_by': element, 'stack': hits, 'duration': 2, 'apart': 'trigger'}, **changes)


WEARING = (HELD,) + tuple(wears(element) for element in ELEMENTS)


def shielded(build, *rows):
    (one,) = under(build, 'dofus3', *(rows or WEARING))
    return one


def replay(turn, build):
    rules = load_rules('dofus3')
    return (total(attackers.same_turn(turn, build, rules))
            + wearing.let_through(attackers.outcomes_of(turn, rules), build))


def hit(element, roll, critical, percent):
    """One hit of the monster STATS by hand: raised, less the fixed resistances, then the % held at the cap."""
    raised = (roll * (100 + {1: 100, 2: 50}[element] + 100) // 100 + 4 + {1: 3, 2: 0}[element]
              + (6 if critical else 0))
    return percent_stage(max(raised - FLAT - (CRIT_FLAT if critical else 0), 0), min(percent, CAP), load_rules('dofus3'))


def by_enumeration(casts, held, bonus, loss, most):
    """The mean over every critical, draw and roll of these casts, one fight each, the shield counted down as it goes."""
    mean = 0.0
    sides = []
    for one in casts:
        for critical, odds in ((0, 1 - one.crit), (1, one.crit)):
            rows = [each for each in one.rows if each.critical in (critical, 2)]
            drawn = [each for each in rows if each.chance < 1]
            sides.append([(odds * (each.chance if each else 1 - sum(other.chance for other in drawn)), critical,
                           [other for other in rows if other.chance == 1 or other is each])
                          for each in drawn + [None]])
    for fight in itertools.product(*[first + second for first, second in zip(sides[::2], sides[1::2])]):
        odds = math.prod(chance for chance, _critical, _rows in fight)
        taken = {1: 0, 2: 0}
        for _chance, critical, rows in fight:
            for each in rows:
                percent = held + bonus - loss * min(taken[each.element], most)
                rolls = range(each.low, each.high + 1)
                mean += odds * sum(hit(each.element, roll, critical, percent) for roll in rolls) / len(rolls)
                taken[each.element] += 1
    return mean


class AMonstersHitsTests(SimpleTestCase):

    def _turn(self, *spells, **options):
        return attackers.strongest_turn(list(spells), frozenset(), STATS, options.get('on', target()),
                                        load_rules('dofus3'))

    def test_the_first_hit_meets_the_whole_bonus_and_the_next_ones_five_less_each(self):
        turn = self._turn(spell([row(80)], cost=3))
        self.assertEqual([3], [times for _cast, times in turn.casts])
        self.assertEqual([97, 106, 116], [hit(2, 80, False, percent) for percent in (50, 45, 40)])
        self.assertAlmostEqual(97 + 106 + 116, replay(turn, shielded(target())))

    def test_two_lines_of_one_cast_are_two_hits(self):
        turn = self._turn(spell([row(80), row(80)], cost=9))
        self.assertAlmostEqual(97 + 106, replay(turn, shielded(target())))

    def test_a_hit_wears_only_the_resistance_in_its_own_element(self):
        turn = self._turn(spell([row(80), row(80, element=1), row(80)], cost=9))
        self.assertAlmostEqual(97 + hit(1, 80, False, 50) + 106, replay(turn, shielded(target())))

    def test_the_loss_stops_with_its_stacks_at_the_resistance_of_the_build(self):
        turn = self._turn(spell([row(80)] * 8, cost=9))
        self.assertAlmostEqual(sum(hit(2, 80, False, percent) for percent in (50, 45, 40, 35, 30, 25, 25, 25)),
                               replay(turn, shielded(target())))

    def test_the_loss_comes_off_the_sum_above_the_cap(self):
        build = target().replace(percent=(40,) * 5)
        turn = self._turn(spell([row(80)] * 5, cost=9), on=build)
        self.assertAlmostEqual(sum(hit(2, 80, False, percent) for percent in (65, 60, 55, 50, 45)),
                               replay(turn, shielded(build)))
        self.assertEqual(hit(2, 80, False, 50), hit(2, 80, False, 65))

    def test_a_hit_for_later_wears_nothing_of_this_turn(self):
        turn = self._turn(spell([row(80, when=attackers.TURN_BEGIN), row(80)], cost=9))
        self.assertAlmostEqual(97, replay(turn, shielded(target())))

    def test_any_turn_is_the_mean_of_its_fights_played_one_by_one(self):
        draw = random.Random(13)
        told = 0
        for _turn in range(60):
            spells = []
            for number in range(draw.randint(1, 2)):
                rows = [row(low, low + draw.randint(0, 4), element=draw.choice((1, 2)), critical=critical)
                        for critical in (0, 1) for low in draw.choices(range(5, 90), k=draw.randint(1, 3))]
                if draw.random() < 0.5:
                    at = draw.randint(0, 1)
                    rows[at:at] = [row(draw.randint(20, 90), element=draw.choice((1, 2)), chance=chance, critical=2)
                                   for chance in (0.5, 0.3)]
                spells.append(spell(rows, 'Bite %d' % number, cost=draw.choice((3, 4)), limit=2,
                                    crit=draw.choice((0.1, 0.35))))
            held, bonus, loss, most = (draw.choice(choice) for choice in ((0, 20, 45), (20, 25), (4, 5, 7), (2, 5)))
            build = target().replace(percent=(held,) * 5)
            turn = self._turn(*spells, on=build)
            build = shielded(build, dict(HELD, min=bonus, max=bonus),
                             *(wears(element, loss, most) for element in ELEMENTS))
            casts = [cast.spell for cast, times in turn.casts for _time in range(times)]
            with self.subTest(casts=casts):
                self.assertAlmostEqual(by_enumeration(casts, held, bonus, loss, most), replay(turn, build), places=6)
            told += len(casts) > 1
        self.assertGreater(told, 40)

    def test_hits_drawn_more_than_once_in_a_cast_leave_no_number(self):
        turn = self._turn(spell([row(40, chance=0.5) for _draw in range(4)], cost=9))
        self.assertIsNone(attackers.outcomes_of(turn, load_rules('dofus3')))
        self.assertIsNone(duels._total_under(turn, shielded(target()), load_rules('dofus3')))
        self.assertEqual([], duels._saved([('Ward', [None])], 500, [None]))


class ABuildsHitsTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')
        for patch in turn_patches():
            patch.start()
            self.addCleanup(patch.stop)

    STATS = {'str': 500, 'int': 500, 'cha': 500, 'agi': 500, 'pow': 60, 'dam': 20, 'ch': 30, 'ap': 11, 'cridam': 15}

    def test_each_hit_of_a_cast_is_its_lines_read_one_by_one(self):
        compared = 0
        rules = load_rules('dofus3')
        build = shielded(target().replace(percent=(5, 10, 35, 0, 15), crit_flat=10))
        for char_class in defense_turn.defense_rows('dofus3'):
            stats = _stats('dofus3', self.STATS)
            for castable in spell_combo.castable_spells(char_class, 200, 'dofus3'):
                if (castable.buffs or getattr(castable, 'taken', None) or getattr(castable, 'recasts', None)
                        or castable.late_by_effect or len(castable.plain_alternatives or ()) != 1
                        or len(castable.crit_alternatives or ()) != 1 or getattr(castable, 'counter_views', None)
                        or getattr(castable, 'state_view', None) or getattr(castable, 'hp_share', None)
                        or getattr(castable, 'gauge_keeps', None)
                        or any(getattr(row, 'drawn', None) for row in castable.plain_alternatives[0])):
                    continue
                keys = dict(standing={}, game_version='dofus3', caster_level=200, target=build)
                found_total, order = spell_combo.best_turn(stats, [castable], 11, **keys)
                if not found_total:
                    continue
                struck = []
                again = spell_combo.same_turn(stats, [castable], 11, order, struck=struck, **keys)
                odds = spell_combo.crit_chance(castable.crit_rate, stats, 'dofus3')
                states, mean = {(0,) * len(ELEMENTS): 1.0}, 0.0
                for _cast in order:
                    after = {}
                    for state, weight in states.items():
                        for critical, chance, rows in ((False, 1 - odds, castable.plain_alternatives[0]),
                                                       (True, odds, castable.crit_alternatives[0])):
                            taken = list(state)
                            for effect in rows:
                                (damage,) = calculate_damage([effect], stats, critical, True)
                                if damage.heals or not damage.max_dam:
                                    continue
                                place = ELEMENTS.index(damage.element)
                                span = int(effect.max_dam) - int(effect.min_dam)
                                rolls = [damage.min_dam + (damage.max_dam - damage.min_dam) * step / max(span, 1)
                                         for step in range(span + 1)]
                                percent = percent_resisted(build.percent[place] - 5 * min(taken[place], 5), True,
                                                           'dofus3')
                                mean += weight * chance * expected_hit(
                                    rolls, percent, rules, FLAT + (10 if critical else 0))
                                taken[place] += 1
                            after[tuple(taken)] = after.get(tuple(taken), 0.0) + weight * chance
                    states = after
                with self.subTest(char_class=char_class, spell=castable.name):
                    self.assertAlmostEqual(mean, sum(damage for _name, damage in again)
                                           + wearing.let_through(struck, build), places=6)
                compared += len(order) > 1
        self.assertGreater(compared, 80)

    def test_the_hits_told_one_by_one_add_up_to_what_each_turn_deals_at_once(self):
        build = target().replace(percent=(5, 10, 35, 0, 15), crit_flat=10)
        summed = 0
        for version in ('dofus3', 'beta'):
            set_current_game_version(version)
            on, stats = build.replace(version=version), _stats(version, self.STATS)
            keys = dict(standing={}, game_version=version, target=on)
            for char_class in defense_turn.defense_rows(version):
                for level in (50, 100, 200):
                    spells = spell_combo.castable_spells(char_class, level, version)
                    _total, order = spell_combo.best_turn(stats, spells, 11, caster_level=level, **keys)
                    struck = []
                    spell_combo.same_turn(stats, spells, 11, order, caster_level=level, struck=struck, **keys)
                    at_once = sum(damage for _name, damage in order) - sum(
                        spell_combo.delayed_by_cast(stats, spells, order, **keys))
                    with self.subTest(version=version, char_class=char_class, level=level):
                        self.assertAlmostEqual(at_once, sum(
                            odds * damage(on) for outcomes in struck for odds, hits in outcomes
                            for _element, damage in hits), places=6)
                        for outcomes in struck:
                            self.assertAlmostEqual(1, sum(odds for odds, _hits in outcomes))
                    summed += len(struck) > 1
        self.assertGreater(summed, 80)

    def _duel(self, *rows):
        set_current_game_version('dofus3')
        char, solution = fake_build('dofus3', 1, 'Mine', CLASS, BUILDS['A'][1])
        other = fake_build('dofus3', 2, 'Theirs', *BUILDS['B'])
        with mock.patch.object(defense_turn, 'defense_rows', return_value={CLASS: [entry(*rows)]}):
            turn = duels.their_turn(char, solution, build_target(*other, 'dofus3', 'b2'), 'dofus3')
            monster = duels.their_turn(char, solution, read_target('dofus3', 'm165.9')[0], 'dofus3')
        return [[line['points'] for line in each['saved']] for each in (turn, monster)]

    def test_both_panels_save_less_than_without_the_wear_and_more_than_with_the_bonus_gone(self):
        never, once = wears(FIRE, 0), [wears(element, 25, 1) for element in ELEMENTS]
        for whole, worn, gone in zip(self._duel(HELD, never), self._duel(*WEARING), self._duel(HELD, *once)):
            self.assertLess(0, gone[0])
            self.assertLess(gone[0], worn[0])
            self.assertLess(worn[0], whole[0])
        self.assertEqual(self._duel(HELD), self._duel(HELD, never))


class TheRowsTheWearIsReadFromTests(SimpleTestCase):

    def test_a_loss_that_is_not_one_stack_at_each_hit_in_its_element_leaves_no_number(self):
        self.assertEqual(wearing.Wear((5,) * 5, 5), found('dofus3', entry(*WEARING))[0].wears)
        self.assertEqual((0, 5, 0, 0, 0), found('dofus3', entry(HELD, wears(FIRE)))[0].wears.percent)
        for change in ({'apart': None}, {'apart': 'state'}, {'worn_by': None}, {'worn_by': EARTH}, {'stack': None},
                       {'duration': 0}, {'max': 9}, {'kind': 'resist_kind_lost'}):
            with self.subTest(change=change):
                self.assertEqual([], found('dofus3', entry(HELD, wears(FIRE, **change))))
        self.assertEqual([], found('dofus2', entry(*WEARING)))
        self.assertEqual([], found('dofus3', entry(HELD, wears(FIRE), wears(FIRE, 4))))
        self.assertEqual([], found('dofus3', entry(HELD, wears(FIRE), wears(EARTH, hits=3))))

    def test_the_generator_reads_the_hit_that_wears_a_resistance_and_its_stacks(self):
        generator = itemscraper_module('generate_defense_spells')
        wording = '-#1 to -#2% fire resistance'
        effect = {'effect_id': 218, 'dice': {'min': 5}, 'duration': 2, 'triggers': 'DF'}
        made = generator.row_of(effect, 'resist_percent_lost', wording, {'max_stack': 5})
        self.assertEqual((FIRE, FIRE, 5), (made['against'], made['worn_by'], made['stack']))
        for triggers, level in (('I', {'max_stack': 5}), ('D', {'max_stack': 5}), ('DF|DE', {'max_stack': 5}),
                                ('DF', {'max_stack': -1}), ('DF', {})):
            with self.subTest(triggers=triggers, level=level):
                self.assertNotIn('worn_by', generator.row_of(dict(effect, triggers=triggers), 'resist_percent_lost',
                                                             wording, level))

    def test_the_elemental_shield_wears_to_nothing_at_both_its_ranks(self):
        for version in ('dofus3', 'beta'):
            for level, bonus in ((70, 20), (137, 25)):
                (one,) = protections.lasting_protections('Huppermage', level, version)
                with self.subTest(version=version, level=level):
                    self.assertEqual((13682, (bonus,) * 5), (one.spell_id, one.percent))
                    self.assertEqual((bonus,) * 5, tuple(one.wears.hits * points for points in one.wears.percent))
            self.assertEqual([], protections.lasting_protections('Huppermage', 69, version))
