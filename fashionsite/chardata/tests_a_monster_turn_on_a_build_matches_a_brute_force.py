# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The turn a monster grade deals a build is the best an exhaustive search finds within its AP, its limits
and its cooldowns, and each cast is worth its own rows' mean after the build's resistances."""
import itertools
import json
import math
import random
import sqlite3
from unittest import mock

from django.core.cache import caches
from django.test import RequestFactory, SimpleTestCase

from chardata import attackers, duels, spells_view
from chardata.attackers import Row, Spell
from chardata.targets import Target, build_target, read_target
from chardata.tests import itemscraper_module
from chardata.tests_a_duel_reads_the_same_function_both_ways import BUILDS, fake_build, turn_patches
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.combat.target_masks import CONDITION, NEVER, why_it_misses_a_player
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import set_current_game_version
from fashionistapulp.translation import LANGUAGES

WITH_CHARACTERISTICS = ('dofus3', 'beta')
WITHOUT = ('dofus2', 'touch', 'retro')
PERCENT, FLAT, CRIT_FLAT = 25, 10, 5
STATS = {'strength': 100, 'intelligence': 50, 'chance': 0, 'agility': 20, 'percent_damage_bonus': 100,
         'damage_bonus': 4, 'earth_damage_bonus': 3, 'fire_damage_bonus': 0, 'water_damage_bonus': 0,
         'air_damage_bonus': 0, 'neutral_damage_bonus': 0, 'action_points': 9, 'critical_hit_bonus': 0,
         'critical_damage_bonus': 6}


def target(hp=3000, **fields):
    return Target(version='dofus3', kind='build', ref=('b', 1), level=200, hp=hp, percent=(PERCENT,) * 5,
                  flat=(FLAT,) * 5, crit_flat=CRIT_FLAT, is_player=True, **fields)


def row(low, high=0, element=2, kind='damage', misses=None, when=None, chance=1.0, zone='P1', critical=0):
    return Row(kind, element, low, max(low, high), misses, when, chance, zone, critical)


def spell(rows, name='Bite', cost=3, limit=None, cooldown=0, crit=0.0, criterion=None, relays=False):
    return Spell(name, name, cost, limit, cooldown, crit, criterion, relays, rows)


def turn(*spells, **options):
    return attackers.strongest_turn(list(spells), options.get('held', frozenset()),
                                    dict(STATS, **options.get('stats', {})), options.get('on', target()),
                                    load_rules('dofus3'))


def total(played):
    return sum(cast.now * times for cast, times in played.casts)


def fire_hit(roll, critical=False):
    raised = roll * (100 + 50 + 100) // 100 + 4 + (6 if critical else 0)
    return math.floor(max(raised - FLAT - (CRIT_FLAT if critical else 0), 0) * (100 - PERCENT) / 100)


class OneCastTests(SimpleTestCase):

    def _worth(self, rows, **fields):
        return attackers.one_cast(spell(rows, **fields), STATS, target(), load_rules('dofus3')).now

    def test_a_cast_is_worth_the_mean_of_every_roll_after_the_resistances(self):
        self.assertAlmostEqual(sum(map(fire_hit, range(20, 31))) / 11, self._worth([row(20, 30)]))

    def test_a_critical_row_weighs_its_odds_and_adds_the_critical_bonus(self):
        worth = self._worth([row(20), row(30, critical=1)], crit=0.2)
        self.assertAlmostEqual(0.8 * fire_hit(20) + 0.2 * fire_hit(30, True), worth)

    def test_rows_drawn_at_random_count_at_their_odds_and_never_as_a_sum(self):
        drawn = [row(40, chance=0.25) for _draw in range(4)]
        self.assertAlmostEqual(fire_hit(40), self._worth(drawn))
        self.assertAlmostEqual(0.5 * fire_hit(40), self._worth(drawn[:2]))

    def test_a_centre_hit_and_the_ring_around_it_never_add_up_on_one_cell(self):
        self.assertAlmostEqual(fire_hit(50), self._worth([row(50), row(30, zone='O1')]))
        self.assertAlmostEqual(fire_hit(50), self._worth([row(30), row(50, zone='C3,1')]))
        self.assertAlmostEqual(fire_hit(50) + fire_hit(30), self._worth([row(50), row(30, zone='C3')]))

    def test_a_share_of_hp_and_a_hit_off_the_player_are_worth_nothing(self):
        self.assertEqual(0, self._worth([row(50, kind='other'), row(60, misses=NEVER),
                                         row(70, misses=CONDITION)]))

    def test_a_later_row_stands_apart_from_the_hit_of_the_cast(self):
        cast = attackers.one_cast(spell([row(20), row(50, when=attackers.TURN_BEGIN)]), STATS, target(),
                                  load_rules('dofus3'))
        self.assertAlmostEqual(fire_hit(20), cast.now)
        self.assertEqual({attackers.TURN_BEGIN: fire_hit(50)}, cast.apart)

    def test_when_a_row_lands_comes_from_its_trigger_and_delay(self):
        for triggers, delay, expected in (('I', 0, None), ('', 0, None), ('I', 2, 'later_turn'),
                                          ('TB', 0, 'turn_begin'), ('TE', 0, 'turn_end'),
                                          ('TE', 1, 'later_turn'), ('H', 0, 'trigger'),
                                          ('P|MPA', 0, 'trigger')):
            with self.subTest(triggers=triggers, delay=delay):
                self.assertEqual(expected, attackers.when_it_lands(triggers, delay))


class TheSearchTests(SimpleTestCase):

    def _exhaustive(self, options, ap):
        best = (0, 0)
        for casts in itertools.product(*(range((ap // cost if cost else limit) + 1) if limit is None
                                         else range(limit + 1) for cost, limit, _worth in options)):
            if sum(times * option[0] for times, option in zip(casts, options)) <= ap:
                best = max(best, tuple(sum(times * option[2][part] for times, option in zip(casts, options))
                                       for part in (0, 1)))
        return best

    def test_the_turn_found_is_the_best_of_every_turn_that_fits(self):
        draw = random.Random(7)
        for case in range(400):
            options = []
            for _option in range(draw.randint(1, 5)):
                cost = draw.randint(0, 6)
                options.append((cost, draw.choice([None, 1, 2, 3]) if cost else draw.randint(1, 2),
                                (draw.choice([0, draw.randint(1, 90)]), draw.randint(0, 40))))
            ap = draw.randint(0, 14)
            played = attackers.fill_turn(options, ap)
            with self.subTest(case=case, options=options, ap=ap):
                self.assertLessEqual(sum(options[index][0] * times for index, times in played.items()), ap)
                for index, times in played.items():
                    self.assertLessEqual(times, options[index][1] or times)
                self.assertEqual(self._exhaustive(options, ap), tuple(
                    sum(options[index][2][part] * times for index, times in played.items())
                    for part in (0, 1)))

    def test_the_limit_of_casts_and_the_ap_bound_the_turn(self):
        strong, weak = spell([row(90)], 'Maul', limit=1), spell([row(30)], 'Nip', cost=2)
        played = turn(strong, weak)
        self.assertEqual([('Maul', 1), ('Nip', 3)], [(cast.spell.name, n) for cast, n in played.casts])
        self.assertAlmostEqual(fire_hit(90) + 3 * fire_hit(30), total(played))

    def test_what_is_left_of_the_ap_goes_to_damage_that_lands_later(self):
        later = spell([row(80, when=attackers.TURN_END)], 'Venom', cost=2, limit=1)
        played = turn(spell([row(30)], cost=7, limit=1), later)
        self.assertEqual(['Bite', 'Venom'], [cast.spell.name for cast, _times in played.casts])
        self.assertAlmostEqual(fire_hit(30), total(played))

    def test_a_spell_waiting_for_a_state_is_named_and_not_cast(self):
        gated = spell([row(90)], 'Rage', criterion='HS=5')
        self.assertEqual(([], ['Rage']), (turn(gated).casts, turn(gated).needs_state))
        held = turn(gated, held=frozenset([5]))
        self.assertEqual((['Rage'], []), ([cast.spell.name for cast, _n in held.casts], held.needs_state))

    def test_a_criterion_reads_its_states_its_choices_and_its_brackets(self):
        for criterion, states, expected in (
                (None, (), True), ('HS!7', (), True), ('HS!7', (7,), False), ('HS=1&HS!2', (1,), True),
                ('HS=1&HS!2', (1, 2), False), ('HS=3|HS=4', (4,), True), ('HS=3|HS=4', (), False),
                ('(HS=515&HS!7)|HS=517', (515, 7), False), ('HS=3|(HS=45&HS=30&HS!8)', (45, 30), True),
                ('PL>50', (), False)):
            with self.subTest(criterion=criterion, states=states):
                self.assertEqual(expected, attackers.meets(criterion, frozenset(states)))

    def test_a_spell_whose_dice_alone_exceed_the_hp_counts_once(self):
        played = turn(spell([row(9999)], cost=1), on=target(hp=3000))
        self.assertEqual([1], [times for _cast, times in played.casts])
        self.assertTrue(played.casts[0][0].kills)
        self.assertEqual([9], [times for _cast, times in turn(spell([row(999)], cost=1)).casts])

    def test_the_hits_left_out_are_named_once_each(self):
        played = turn(spell([row(5), row(9, kind='other'), row(9, misses=NEVER)], relays=True),
                      spell([row(9, misses=CONDITION)], 'Howl'))
        self.assertEqual(list(attackers.UNCOUNTED), played.uncounted)
        self.assertEqual([], turn(spell([row(5)])).uncounted)

    def test_a_player_resistance_past_the_cap_is_worth_nothing_more(self):
        at_cap, above = (total(turn(spell([row(90)]), on=target().replace(percent=(value,) * 5)))
                         for value in (50, 80))
        self.assertEqual(at_cap, above)


class MaskTests(SimpleTestCase):

    def test_who_a_row_lands_on(self):
        for mask, states, expected in (
                ('A', (), None), ('a,A', (), None), ('H,I,M,D', (), None), ('L,M', (), None),
                ('S', (), NEVER), ('I', (), NEVER), ('D,J,M,e279', (), NEVER), ('C', (), NEVER),
                ('g', (), NEVER), ('A,F6118', (), NEVER), ('A,f3522', (), None), ('A,E42', (), CONDITION),
                ('A,e42', (), None), ('A,*E9', (), CONDITION), ('A,*E9', (9,), None), ('A,*e9', (9,), CONDITION),
                ('A,v50', (), None), ('A,V50', (), CONDITION), ('A,*V90', (), CONDITION), ('A,p', (), None),
                ('A,*F31', (), None), ('A,*f31', (), CONDITION), ('A,R', (), CONDITION)):
            with self.subTest(mask=mask, states=states):
                self.assertEqual(expected, why_it_misses_a_player(mask, 31, states))


class StoredTurnDataTests(SimpleTestCase):

    def test_a_draw_gives_each_row_the_odds_of_its_group(self):
        chances = itemscraper_module('store_monster_spells').draw_chances
        self.assertEqual([0, 25, 25, 75, 75], chances([
            {'random': 0, 'group': 0}, {'random': 12.5, 'group': 1}, {'random': 12.5, 'group': 1},
            {'random': 37.5, 'group': 2}, {'random': 37.5, 'group': 2}]))
        self.assertEqual([50, 50], chances([{'random': 50, 'group': 0}, {'random': 50, 'group': 0}]))

    def _storer(self, rows_by_spell):
        store = itemscraper_module('store_monster_spells')
        spells = {number: {'spellLevels': [number]} for number in rows_by_spell}
        levels = {number: {'id': number, 'grade': 1, 'effects': rows} for number, rows in rows_by_spell.items()}
        return store, spells, levels

    @staticmethod
    def _effect(effect_id, number=0, grade=0, mask='A', **extra):
        return dict({'actionId': effect_id, 'diceNum': number, 'diceSide': grade, 'targetMask': mask,
                     'triggers': 'I', 'duration': 0, 'delay': 0, 'random': 0, 'value': 0}, **extra)

    def test_a_grade_tells_whether_a_spell_it_runs_or_places_hits_a_player(self):
        store, spells, levels = self._storer({
            1: [self._effect(1160, 2, 1)], 2: [self._effect(401, 3, 1)], 3: [self._effect(97, 5, 9)],
            4: [self._effect(1160, 5, 1)], 5: [self._effect(97, 5, 9, mask='g')],
            6: [self._effect(1160, 6, 1)]})
        relays = [store.relays_damage(levels[number], {97: 'damage'}, {1160}, spells, levels)
                  for number in (1, 2, 3, 4, 6)]
        self.assertEqual([True, True, False, False, False], relays)

    def test_the_starting_states_are_those_its_first_spell_gives_for_the_whole_fight(self):
        store, spells, levels = self._storer({
            1: [self._effect(950, mask='C', value=7, duration=-1), self._effect(1160, 2, 1, mask='C'),
                self._effect(950, mask='C', value=8, duration=2), self._effect(950, mask='A', value=9, duration=-1),
                self._effect(950, mask='C,e1', value=10, duration=-1)],
            2: [self._effect(950, mask='c', value=11, duration=-1), self._effect(951, mask='C', value=7)]})
        self.assertEqual({11}, store.starting_states(levels[1], {1160}, spells, levels))


class StoredMonstersTests(SimpleTestCase):

    def _rows(self, version, sql, params=()):
        conn = sqlite3.connect(get_items_db_path(version))
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def test_no_turn_casts_a_spell_the_grade_lacks_or_whose_state_it_does_not_hold(self):
        for version in WITH_CHARACTERISTICS:
            gated = self._rows(version, "SELECT DISTINCT s.monster_ankama_id FROM monster_spells s "
                                        "JOIN monster_spell_levels l USING (spell_ankama_id) "
                                        "WHERE l.states_criterion LIKE '%HS=%' ORDER BY 1 LIMIT 120")
            refused = cast_gated = 0
            for (monster_id,) in gated:
                held = dict(self._rows(version, 'SELECT grade, states FROM monster_starting_states '
                                                'WHERE monster_ankama_id = ?', (monster_id,)))
                for grade, mapping in self._rows(
                        version, 'SELECT g.grade, group_concat(s.spell_ankama_id || ":" || s.grade_mapping, ";") '
                                 'FROM monster_grades g JOIN monster_spells s USING (monster_ankama_id) '
                                 'WHERE monster_ankama_id = ? GROUP BY g.grade', (monster_id,)):
                    played = attackers.monster_turn(version, monster_id, grade, target())
                    if played is None:
                        continue
                    states = {int(state) for state in held.get(grade, '').split(',') if state}
                    refused += len(played.needs_state)
                    known = dict(part.split(':') for part in mapping.split(';'))
                    for cast, _times in played.casts:
                        grades = known[str(cast.spell.id)].split(',')
                        self.assertNotEqual('0', grades[grade - 1])
                        self.assertTrue(attackers.meets(cast.spell.criterion, states))
                        cast_gated += 'HS=' in (cast.spell.criterion or '')
            with self.subTest(version=version):
                self.assertGreater(refused, 50)
                self.assertGreater(cast_gated, 10)

    def test_no_stored_spell_that_hits_is_free_and_without_a_limit_for_the_monster_casting_it(self):
        for version in WITH_CHARACTERISTICS:
            free = self._rows(
                version, "SELECT d.target_mask FROM monster_spells s JOIN monster_spell_levels l "
                         "USING (spell_ankama_id) JOIN monster_spell_damage d "
                         "ON d.spell_ankama_id = l.spell_ankama_id AND d.grade = l.grade "
                         "WHERE l.ap_cost = 0 AND l.max_per_turn = 0 AND l.max_per_target = 0 "
                         "AND l.cast_interval = 0 AND l.states_criterion IS NULL AND d.kind != 'other' "
                         "AND (',' || s.grade_mapping || ',') LIKE '%,' || l.grade || ',%'")
            with self.subTest(version=version):
                self.assertEqual([], [mask for mask, in free if why_it_misses_a_player(mask) is None])


class TheirTurnPayloadTests(SimpleTestCase):

    def setUp(self):
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')
        for patch in turn_patches():
            patch.start()
            self.addCleanup(patch.stop)

    def _post(self, version, token):
        set_current_game_version(version)
        char, solution = fake_build(version, 1, 'Mine', *BUILDS['A'])
        request = RequestFactory().post('/best_combo/', {'target': token, 'pushback': 'false'})
        request.game_version = version
        with mock.patch.object(spells_view, 'get_solution', return_value=solution):
            payload = json.loads(spells_view._best_combo_response(request, char).content)
        return payload, build_target(char, solution, version)

    def _hitter(self, version):
        conn = sqlite3.connect(get_items_db_path(version))
        try:
            return conn.execute(
                "SELECT s.monster_ankama_id, g.grade FROM monster_spells s JOIN monster_grades g "
                "USING (monster_ankama_id) JOIN monster_names n USING (monster_ankama_id) "
                "JOIN monster_spell_damage d ON d.spell_ankama_id = s.spell_ankama_id AND d.grade = 1 "
                "WHERE s.grade_mapping = '1,1,1,1,1' AND d.target_mask = 'A' AND d.triggers = 'I' "
                "AND d.kind = 'damage' AND g.level > 150 AND g.action_points > 5 AND g.strength > 0 "
                "ORDER BY 1, 2 LIMIT 1").fetchone()
        finally:
            conn.close()

    def test_the_panel_total_is_the_turn_its_casts_add_up_to(self):
        for version in WITH_CHARACTERISTICS:
            monster_id, grade = self._hitter(version)
            payload, build = self._post(version, 'm%d.%d' % (monster_id, grade))
            theirs = payload['their_turn']
            played = attackers.monster_turn(version, monster_id, grade, build)
            with self.subTest(version=version):
                self.assertGreater(theirs['total'], 0)
                self.assertEqual(int(round(total(played))), theirs['total'])
                self.assertEqual(theirs['total'], sum(cast['damage'] for cast in theirs['casts']))
                self.assertEqual(theirs['total'], theirs['casts'][-1]['running'])
                self.assertEqual(int(round(100 * theirs['total'] / build.hp)), theirs['hp_share'])
                self.assertIn(str(duels.STRONGEST_NOTE), theirs['notes'])

    def test_a_version_without_the_characteristics_gives_one_sentence_and_no_number(self):
        from chardata.targets import _monster_index
        for version in WITHOUT:
            monster_id, _names, grades = _monster_index(version)[0][0]
            theirs = self._post(version, 'm%d.%d' % (monster_id, grades[0][0]))[0]['their_turn']
            missing = (duels.NO_CHARACTERISTICS_NOTE if attackers.knows_monster_spells(version)
                       else duels.NO_SPELLS_NOTE)
            with self.subTest(version=version):
                self.assertEqual((None, [], [str(missing)]),
                                 (theirs['total'], theirs['casts'], theirs['notes']))

    def test_a_typed_target_still_has_no_turn(self):
        payload = self._post('dofus3', 'c0.0.0.0.0_0.0.0.0.0_0_0_100_m')[0]
        self.assertNotIn('their_turn', payload)
        self.assertIn('target', payload['best_combo'])

    def test_the_casts_say_what_bounds_them(self):
        build = target(hp=500)
        rows = [row(20, chance=0.5), row(20, chance=0.5)]
        played = turn(spell(rows, 'Draw', cost=2, limit=2, cooldown=3), spell([row(600)], 'Doom', limit=2),
                      on=build)
        monster = read_target('dofus3', 'm31.1')[0]
        with mock.patch.object(attackers, 'monster_turn', return_value=played):
            casts = duels.monster_turn_on(build, monster, 'dofus3')['casts']
        self.assertEqual(['Doom', 'Draw', 'Draw'], [cast['name'] for cast in casts])
        self.assertEqual(str(duels.CAST_NOTES['kills']), casts[0]['note'])
        self.assertEqual('%s; %s' % (duels.CAST_NOTES['drawn'], duels.CAST_NOTES['cooldown']), casts[1]['note'])
        self.assertEqual(['', '', '2/2'], [cast['limit_mark'] for cast in casts])

    def test_every_sentence_is_translated_in_each_site_language(self):
        from django.utils import translation
        sentences = [duels.NO_CHARACTERISTICS_NOTE, duels.NO_SPELLS_NOTE, duels.NO_HIT_NOTE, duels.STRONGEST_NOTE,
                     duels.NEEDS_STATE_NOTE, duels.NOT_COUNTED_NOTE, spells_view._CONDITIONAL_LABELS['trigger']]
        sentences += list(duels.UNCOUNTED_HITS.values()) + list(duels.CAST_NOTES.values())
        with translation.override('en'):
            english = [str(sentence) for sentence in sentences]
        for language in LANGUAGES:
            if language == 'en':
                continue
            with self.subTest(language=language), translation.override(language):
                self.assertEqual([], [text for text, sentence in zip(english, sentences)
                                      if str(sentence) == text])
