# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What a lasting protection saves is the incoming turn's total less the total of the same casts on the build under it."""
import math
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase
from django.utils import translation

from chardata import attackers, defense_turn, duels, protections, spell_combo, spells_view
from chardata.tests import itemscraper_module
from chardata.tests_a_duel_reads_the_same_function_both_ways import (BUILDS, _stats, fake_build,
                                                                             turn_patches)
from chardata.tests_a_monster_turn_on_a_build_matches_a_brute_force import (CRIT_FLAT, FLAT, STATS, row, spell,
                                                                            target)
from chardata.targets import ELEMENTS, Target, build_target, read_target
from fashionistapulp.combat.mitigation import percent_resisted
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.dofus_constants import FIRE, NEUTRAL
from fashionistapulp.structure import set_current_game_version

CLASS = 'Feca'
ALL_PERCENT = {'kind': 'resist_percent', 'effect_id': 1076, 'min': 20, 'max': 20, 'against': 'all', 'duration': 2}
CRITICAL = {'kind': 'resist_kind', 'effect_id': 420, 'min': 60, 'max': 60, 'against': 'critical', 'duration': 1}
RETRO_PERCENT = {'kind': 'resist_elements', 'effect_id': 2182, 'min': 45, 'max': 45, 'duration': 4}


def entry(*rows, **fields):
    return dict({'name': 'Ward', 'spell_id': 1, 'levels': [1],
                 'rows': [{fields.pop('aim', 'self'): {'normal': list(rows), 'cast': [0]}}]}, **fields)


def found(version, *entries):
    with mock.patch.object(defense_turn, 'defense_rows', return_value={CLASS: list(entries)}):
        return protections.lasting_protections(CLASS, 200, version)


def under(build, version, *rows):
    (one,) = found(version, entry(*rows))
    return one.on(build)


def fire_hit(roll, percent, crit_flat=None):
    """A fire hit of the monster STATS counted by hand: raised, less the fixed resistances, then the %."""
    raised = roll * (100 + 50 + 100) // 100 + 4 + (6 if crit_flat is not None else 0)
    return math.floor(max(raised - FLAT - (crit_flat or 0), 0) * (100 - percent) / 100)


def monster_turn(*spells):
    return attackers.strongest_turn(list(spells), frozenset(), STATS, target(), load_rules('dofus3'))


def total(casts):
    return sum(cast.now * times for cast, times in casts)


class TheSameCastsOnAProtectedBuildTests(SimpleTestCase):

    def test_each_hit_of_a_spell_meets_the_resistance_for_itself(self):
        turn = monster_turn(spell([row(20), row(50), row(7)], cost=3))
        (build,) = under(target(), 'dofus3', ALL_PERCENT)
        rules = load_rules('dofus3')
        self.assertEqual(3 * sum(fire_hit(roll, 25) for roll in (20, 50, 7)), total(turn.casts))
        self.assertEqual(3 * sum(fire_hit(roll, 45) for roll in (20, 50, 7)),
                         total(attackers.same_turn(turn, build, rules)))

    def test_a_resistance_past_the_cap_takes_nothing_more_off(self):
        rules = load_rules('dofus3')
        cap = percent_resisted(1000, True, 'dofus3')
        for held, met in ((cap - 5, cap), (cap, cap), (cap + 40, cap)):
            build = target().replace(percent=(held,) * 5)
            turn = attackers.strongest_turn([spell([row(80)])], frozenset(), STATS, build, rules)
            (protected,) = under(build, 'dofus3', ALL_PERCENT)
            with self.subTest(held=held):
                self.assertEqual(3 * fire_hit(80, min(held, cap)), total(turn.casts))
                self.assertEqual(3 * fire_hit(80, met), total(attackers.same_turn(turn, protected, rules)))

    def test_a_critical_resistance_larger_than_the_hit_leaves_zero_and_no_less(self):
        turn = monster_turn(spell([row(10), row(12, critical=1)], crit=0.5))
        (build,) = under(target(), 'dofus3', CRITICAL)
        self.assertEqual(0, fire_hit(12, 25, CRIT_FLAT + 60))
        self.assertAlmostEqual(1.5 * (fire_hit(10, 25) + fire_hit(12, 25, CRIT_FLAT)), total(turn.casts))
        self.assertAlmostEqual(1.5 * fire_hit(10, 25),
                               total(attackers.same_turn(turn, build, load_rules('dofus3'))))

    def test_the_attacker_keeps_its_spells_and_its_cell_when_others_now_hit_harder(self):
        fire, earth = row(60), row(40, element=1, zone='O1')
        turn = monster_turn(spell([fire, earth], 'Burn', limit=1), spell([row(30, element=1)], 'Claw', limit=1))
        against = dict(ALL_PERCENT, against=FIRE, min=25, max=25)
        (build,) = under(target(), 'dofus3', against)
        rules = load_rules('dofus3')
        again = attackers.same_turn(turn, build, rules)
        self.assertEqual([('Burn', 1), ('Claw', 1)], [(cast.spell.name, times) for cast, times in again])
        self.assertEqual(fire_hit(60, 50), again[0][0].now)
        self.assertNotEqual(turn.casts[0][0].cell, attackers.one_cast(turn.casts[0][0].spell, STATS, build, rules).cell)


class TheReplayOfABuildsTurnTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    WANTED = {'str': 500, 'int': 500, 'cha': 500, 'agi': 500, 'pow': 60, 'dam': 20, 'ch': 30, 'ap': 11, 'cridam': 15}

    def _on(self, version, percent, flat=0):
        return Target(version=version, kind='build', ref=('b', 1), level=200, hp=4000, percent=percent,
                      flat=(flat,) * 5, crit_flat=10, is_player=True)

    def test_the_replay_finds_every_damage_the_search_found(self):
        replayed = 0
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            set_current_game_version(version)
            stats, on = _stats(version, self.WANTED), self._on(version, (10, 20, 30, 0, 15), 8)
            for char_class in defense_turn.defense_rows(version):
                spells = spell_combo.castable_spells(char_class, 200, version)
                for pushback in (False, True):
                    keys = dict(standing={}, game_version=version, caster_level=200, target=on, pushback=pushback)
                    _total, order = spell_combo.best_turn(stats, spells, 11, **keys)
                    again = spell_combo.same_turn(stats, spells, 11, order, **keys)
                    with self.subTest(version=version, char_class=char_class, pushback=pushback):
                        self.assertEqual([name for name, _damage in order], [name for name, _damage in again])
                        for (_name, shown), (_same, damage) in zip(order, again):
                            self.assertAlmostEqual(shown, damage, places=6)
                        replayed += len(order) > 1
        self.assertGreater(replayed, 100)

    def test_one_spell_replayed_on_a_protected_build_is_the_turn_searched_on_it(self):
        compared = 0
        for version in ('dofus3', 'dofus2', 'touch', 'retro'):
            set_current_game_version(version)
            keys, stats = dict(standing={}, game_version=version, caster_level=200), _stats(version, self.WANTED)
            bare, protected = self._on(version, (5,) * 5), self._on(version, (30,) * 5)
            for castable in spell_combo.castable_spells('Cra', 200, version):
                found, order = spell_combo.best_turn(stats, [castable], 11, target=bare, **keys)
                if not found:
                    continue
                again = spell_combo.same_turn(stats, [castable], 11, order, target=protected, **keys)
                less, _order = spell_combo.best_turn(stats, [castable], 11, target=protected, **keys)
                with self.subTest(version=version, spell=castable.name):
                    self.assertAlmostEqual(less, sum(damage for _name, damage in again), places=6)
                    self.assertLess(less, found)
                compared += 1
        self.assertGreater(compared, 40)


class TheRowsASavingIsReadFromTests(SimpleTestCase):

    def test_a_row_that_does_not_surely_stand_through_the_next_turn_is_left_out(self):
        for change in ({'apart': 'later'}, {'apart': 'trigger'}, {'apart': 'ally'}, {'duration': 0}, {'max': 30}):
            with self.subTest(change=change):
                self.assertEqual([], found('dofus3', entry(dict(ALL_PERCENT, **change))))
        for duration in (1, 2, -1):
            with self.subTest(duration=duration):
                self.assertEqual(1, len(found('dofus3', entry(dict(ALL_PERCENT, duration=duration)))))

    def test_a_shield_that_loses_resistance_in_a_way_the_rows_do_not_tell_is_left_out(self):
        loses = {'kind': 'resist_percent_lost', 'effect_id': 219, 'min': 5, 'max': 5, 'duration': 2}
        self.assertEqual([], found('dofus3', entry(ALL_PERCENT, dict(loses, apart='trigger'))))
        self.assertEqual(1, len(found('dofus3', entry(ALL_PERCENT, dict(loses, apart='enemy')))))

    def test_a_kind_no_stage_of_the_turn_reads_leaves_the_whole_spell_without_a_number(self):
        for unread in (dict(CRITICAL, against='melee'), dict(CRITICAL, against='pushback'),
                       {'kind': 'received_multiplier', 'min': 80, 'max': 80, 'duration': 1},
                       {'kind': 'hit_reduction', 'min': 30, 'max': 30, 'duration': 2}):
            with self.subTest(unread=unread):
                self.assertEqual([], found('dofus3', entry(ALL_PERCENT, unread)))
        vitality = {'kind': 'vitality_percent', 'min': 20, 'max': 20, 'duration': 4}
        self.assertEqual([], found('dofus3', entry(vitality)))
        self.assertEqual(1, len(found('dofus3', entry(ALL_PERCENT, vitality))))

    def test_a_critical_resistance_counts_only_where_the_record_subtracts_it(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            rules = load_rules(version)
            counts = rules.enabled('F') and rules.field('crit_flat_on_crit_only') is True
            with self.subTest(version=version):
                self.assertEqual(counts, bool(found(version, entry(CRITICAL))))

    def test_the_generator_names_what_each_resistance_holds_against(self):
        generator = itemscraper_module('generate_defense_spells')
        for wording, against in (('#1 to #2% resistance', 'all'), ('#1 to #2% fire resistance', 'fire'),
                                 ('#1 to #2 critical resistance', 'critical'),
                                 ('#1 to #2% melee resistance', 'melee')):
            kind = 'resist_percent' if '%' in wording and against != 'melee' else 'resist_kind'
            with self.subTest(wording=wording):
                self.assertEqual(against, generator.row_of({'dice': {'min': 5}}, kind, wording, {})['against'])

    def test_every_generated_resistance_names_what_it_holds_against(self):
        for version in defense_turn.VERSIONS:
            rows = [row for entries in defense_turn.defense_rows(version).values() for one in entries
                    for by_aim in one['rows'] for faces in by_aim.values() for row in faces['normal']
                    if row['kind'] in ('resist_percent', 'resist_kind')]
            with self.subTest(version=version):
                self.assertEqual([], [row for row in rows if not row.get('against')])

    def test_no_class_lists_two_savings_a_reader_could_add_up(self):
        counted = set()
        for version in defense_turn.VERSIONS:
            for char_class, entries in defense_turn.defense_rows(version).items():
                for level in sorted({level for one in entries for level in one['levels']}):
                    each = protections.lasting_protections(char_class, level, version)
                    self.assertLess(len(each), 2, (version, char_class, level, 'say that they do not add up'))
                    counted |= {(version, one.spell_id) for one in each}
        self.assertIn(('dofus3', 33223), counted)
        self.assertIn(('retro', 7), counted)
        self.assertIn(('dofus3', 13682), counted)


class WhatTheirTurnSaysTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')
        for patch in turn_patches():
            patch.start()
            self.addCleanup(patch.stop)

    def _duel(self, version, *rows, **stats):
        """Their turn of the Cra build on an invented Feca whose one spell lands these rows."""
        set_current_game_version(version)
        char, solution = fake_build(version, 1, 'Mine', CLASS, dict(BUILDS['A'][1], **stats))
        other = fake_build(version, 2, 'Theirs', *BUILDS['B'])
        with mock.patch.object(defense_turn, 'defense_rows', return_value={CLASS: [entry(*rows)]}):
            return duels.their_turn(char, solution, build_target(*other, version, 'b2'), version), char, solution

    def test_a_builds_turn_is_read_again_with_the_same_casts_and_its_total_stays(self):
        bare, _char, _solution = self._duel('dofus3')
        turn, char, solution = self._duel('dofus3', ALL_PERCENT)
        self.assertEqual([], bare['saved'])
        self.assertEqual(dict(bare, saved=None), dict(turn, saved=None))
        (line,) = turn['saved']
        self.assertEqual(('Ward', 'saves about %d HP' % line['points']), (line['name'], line['text']))
        self.assertGreater(line['points'], 0)
        self.assertLess(line['points'], turn['total'])

    def test_a_resistance_held_at_the_cap_saves_nothing(self):
        held = {'%sresper' % element: 60 for element in ELEMENTS}
        turn, _char, _solution = self._duel('dofus3', ALL_PERCENT, **held)
        self.assertEqual([{'name': 'Ward', 'points': 0, 'text': 'saves nothing'}], turn['saved'])

    def test_a_retro_elemental_resistance_has_no_number_when_the_turn_hits_neutral(self):
        (one,) = found('retro', entry(RETRO_PERCENT))
        self.assertEqual(tuple(None if element == NEUTRAL else 45 for element in ELEMENTS), one.percent)
        without, with_neutral = one.on(target())
        self.assertEqual([25, 70], [each.percent[ELEMENTS.index(NEUTRAL)] for each in (without, with_neutral)])
        self.assertEqual([], duels._saved([('Ward', [without, with_neutral])], 500, [300, 280]))
        self.assertEqual([200], [line['points'] for line in duels._saved(
            [('Ward', [without, with_neutral])], 500, [300, 300])])

    def test_a_monsters_turn_gives_the_same_lines(self):
        set_current_game_version('dofus3')
        char, solution = fake_build('dofus3', 1, 'Mine', CLASS, BUILDS['A'][1])
        monster, _refused = read_target('dofus3', 'm31.1')
        with mock.patch.object(defense_turn, 'defense_rows', return_value={CLASS: [entry(ALL_PERCENT)]}):
            turn = duels.their_turn(char, solution, monster, 'dofus3')
        build = build_target(char, solution, 'dofus3')
        played = attackers.monster_turn('dofus3', 31, 1, build)
        (protected,) = under(build, 'dofus3', ALL_PERCENT)
        less = round(total(attackers.same_turn(played, protected, load_rules('dofus3'))))
        self.assertEqual([turn['total'] - less], [line['points'] for line in turn['saved']])

    def test_a_target_without_a_turn_says_nothing_of_the_protections(self):
        set_current_game_version('dofus2')
        char, solution = fake_build('dofus2', 1, 'Mine', CLASS, BUILDS['A'][1])
        monster, _refused = read_target('dofus2', 'm31.1')
        with mock.patch.object(defense_turn, 'defense_rows', return_value={CLASS: [entry(ALL_PERCENT)]}):
            self.assertFalse(duels.their_turn(char, solution, monster, 'dofus2').get('saved'))
            for other in (None, SimpleNamespace(kind='custom')):
                self.assertIsNone(duels.their_turn(char, solution, other, 'dofus2'))

    def test_each_saving_is_named_as_exactly_one_line_of_the_panel(self):
        named = 0
        for version in ('dofus3', 'beta', 'retro'):
            set_current_game_version(version)
            for char_class in defense_turn.defense_rows(version):
                char, solution = fake_build(version, 1, 'Mine', char_class, BUILDS['A'][1])
                build = build_target(char, solution, version)
                for language in ('en', 'fr', 'de', 'es', 'pt'):
                    with translation.override(language):
                        protected = duels._protected(char, build, version)
                        if not protected:
                            continue
                        listed = [line['name'] for line in
                                  spells_view._best_defense(char, solution, version)['lasting']]
                    for name, _unders in protected:
                        with self.subTest(version=version, char_class=char_class, language=language):
                            self.assertEqual(1, listed.count(name))
                            named += 1
        self.assertGreater(named, 30)
