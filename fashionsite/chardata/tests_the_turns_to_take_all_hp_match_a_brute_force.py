# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The turns that take all of a target's HP are the ones an exhaustive player needs, casting the best turn
its cooldowns, its first castable turns and the AP lost on the turn before allow."""
import itertools
import json
import random
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import RequestFactory, SimpleTestCase
from django.utils import translation

from chardata import attackers, spells_view
from chardata.attackers import TRIGGER, TURN_BEGIN, TURN_END
from chardata.fight_turns import (MAX_TURNS, MORE, TURNS_NOTE, count_turns, share_of_hp, turns_field,
                                  turns_of_casts)
from chardata.spell_combo import _search_best_turn, castable_spells
from chardata.targets import Target, build_target
from chardata.tests_a_duel_reads_the_same_function_both_ways import BUILDS, fake_build, turn_patches
from chardata.tests_a_monster_turn_on_a_build_matches_a_brute_force import row, spell as bite, turn as bites
from chardata.tests_a_turn_spends_the_ap_its_casts_surely_give import STATS
from fashionistapulp.structure import set_current_game_version

LANGUAGES = ('fr', 'es', 'de', 'pt')


def spell(name, now, cost=3, limit=None, cooldown=None, first_turn=None, later=0, lost=0):
    return SimpleNamespace(name=name, now=now, later=later, cost=cost, limit=1 if cooldown else limit,
                           cooldown=cooldown, first_turn=first_turn, ap_lost_next_turn=lost)


def every_turn(spells, ap):
    ranges = [range(min(each.limit or ap, ap // each.cost) + 1) for each in spells]
    for counts in itertools.product(*ranges):
        if sum(each.cost * count for each, count in zip(spells, counts)) <= ap:
            yield counts


def best_by_hand(spells, ap):
    counts = max(every_turn(spells, ap), key=lambda counts: sum(
        (each.now + each.later) * count for each, count in zip(spells, counts)))
    order = [(each.name, each.now + each.later) for each, count in zip(spells, counts)
             for _cast in range(count)]
    return sum(damage for _name, damage in order), order


def landed(castables, order):
    by_name = {each.name: each for each in castables}
    return tuple(sum(getattr(by_name[name], part) for name, _damage in order) for part in ('now', 'later'))


def counted(hp, spells, ap=6, partners=None):
    return turns_of_casts(hp, spells, partners or {}, ap, best_by_hand(spells, ap), best_by_hand, landed)


def played_by_hand(hp, spells, ap):
    """The same fight with a plain list of casts, no turn ever reused."""
    made, left = [], hp
    for turn in range(1, MAX_TURNS + 1):
        left -= sum(each.later for at, each in made if at == turn - 1)
        if left <= 0:
            return turn
        ready = [each for each in spells if turn >= (each.first_turn or 1)
                 and not any(cast is each and turn - at < (each.cooldown or 1) for at, cast in made)]
        left_ap = ap - sum(each.ap_lost_next_turn for at, each in made if at == turn - 1)
        _total, order = best_by_hand(ready, max(left_ap, 0))
        by_name = {each.name: each for each in ready}
        made += [(turn, by_name[name]) for name, _damage in order]
        left -= sum(by_name[name].now for name, _damage in order)
        if left <= 0:
            return turn
    return MORE if made else None


class OneRuleAtATimeTests(SimpleTestCase):

    def test_a_spell_on_a_two_turn_cooldown_hits_every_other_turn(self):
        spells = [spell('Burst', 100, cost=6, cooldown=2), spell('Jab', 10)]
        self.assertEqual([1, 2, 3, 3, 4, 5], [counted(hp, spells) for hp in (100, 120, 121, 220, 240, 241)])

    def test_a_spell_castable_once_a_fight_hits_on_one_turn_alone(self):
        spells = [spell('Once', 100, cost=6, cooldown=63), spell('Jab', 10)]
        self.assertEqual([2, 10, MORE], [counted(hp, spells) for hp in (120, 280, 281)])

    def test_a_spell_held_back_one_turn_adds_nothing_to_the_first(self):
        spells = [spell('Late', 100, cost=6, first_turn=2), spell('Jab', 10)]
        self.assertEqual([1, 2, 2, 3], [counted(hp, spells) for hp in (20, 21, 120, 121)])

    def test_the_ap_a_cast_takes_from_the_next_turn_are_missing_there(self):
        spells = [spell('Debt', 100, cost=3, cooldown=2, lost=3), spell('Jab', 10)]
        self.assertEqual([1, 2, 3, 3], [counted(hp, spells) for hp in (110, 120, 121, 230)])

    def test_an_exact_kill_and_an_overkill_take_the_same_turn_and_one_hp_more_takes_another(self):
        spells = [spell('Jab', 50)]
        self.assertEqual([3, 3, 4], [counted(hp, spells) for hp in (300, 201, 301)])

    def test_no_damage_says_nothing(self):
        self.assertIsNone(counted(100, [spell('Nothing', 0)]))
        self.assertIsNone(counted(None, [spell('Jab', 10)]))
        self.assertIsNone(turns_field(None))

    def test_ten_turns_are_counted_and_the_eleventh_is_more_than_ten(self):
        spells = [spell('Jab', 5)]
        self.assertEqual([MAX_TURNS, MORE, MORE], [counted(hp, spells) for hp in (100, 101, 10 ** 9)])

    def test_a_poison_lands_before_the_next_turn_and_never_on_its_own(self):
        spells = [spell('Venom', 10, cost=6, later=90)]
        self.assertEqual([1, 2, 2, 3], [counted(hp, spells) for hp in (10, 11, 110, 111)])

    def test_a_build_never_casts_both_spells_of_a_variant_pair(self):
        spells = [spell('Left', 100, cost=6, cooldown=2), spell('Right', 90, cost=6), spell('Jab', 10)]
        self.assertEqual(2, counted(190, spells))
        self.assertEqual(3, counted(190, spells, partners={0: {1}, 1: {0}}))

    def test_a_turn_above_the_most_it_can_deal_stops_the_count_early(self):
        played = []
        self.assertEqual(MORE, count_turns(10 ** 6, lambda turn: played.append(turn) or (10, 0), 12))
        self.assertEqual([1], played)


class ABruteForceTests(SimpleTestCase):

    def test_random_spellbooks_need_the_turns_a_plain_replay_of_the_fight_needs(self):
        dice = random.Random(20261219)
        seen = set()
        for case in range(400):
            spells = [spell('S%d' % index, dice.randint(1, 10 ** 6), cost=dice.randint(2, 5),
                            limit=dice.choice((None, 1, 2)), cooldown=dice.choice((None, None, 1, 2, 3, 5, 63)),
                            first_turn=dice.choice((None, None, None, 2, 3)),
                            later=dice.choice((0, 0, dice.randint(1, 10 ** 5))),
                            lost=dice.choice((0, 0, 0, 2)))
                      for index in range(dice.randint(1, 4))]
            hp = dice.randint(1, 12 * 10 ** 6)
            with self.subTest(case=case):
                found = counted(hp, spells, ap=8)
                self.assertEqual(played_by_hand(hp, spells, 8), found)
            seen.add(found)
        self.assertLessEqual(set(range(1, MORE + 1)), seen)

    def test_a_search_walked_again_without_some_spells_finds_the_turn_of_a_new_search(self):
        dice = random.Random(7)
        on = Target(version='dofus3', kind='custom', ref=('c',), hp=9000, percent=(10, -5, 20, 0, 15))
        for version in ('dofus3', 'dofus2', 'touch', 'retro'):
            for char_class in ('Iop', 'Xelor', 'Masqueraider', 'Cra', 'Feca', 'Ouginak'):
                spells = castable_spells(char_class, 200, version)
                if not spells:
                    continue
                extra = dict(game_version=version, caster_level=200, target=on.replace(version=version))
                again = []
                whole = _search_best_turn(dict(STATS), spells, 10, again=again, **extra)
                for left in (10, 7):
                    held = set(dice.sample([each.name for each in spells], len(spells) // 4))
                    held.update(name for name, _damage in whole[1][:1])
                    kept = [each for each in spells if each.name not in held]
                    with self.subTest(version=version, char_class=char_class, ap=left):
                        walked, order = again[0]({each.name for each in kept}, left)
                        self.assertAlmostEqual(_search_best_turn(dict(STATS), kept, left, **extra)[0],
                                               walked, places=6)
                        self.assertFalse(held & {name for name, _damage in order})


class AMonsterTests(SimpleTestCase):

    def test_a_grade_casts_again_once_its_interval_is_over(self):
        played = bites(bite([row(100)], cost=9, limit=1)._replace(interval=3))
        hit = int(round(played.casts[0][0].now))
        self.assertEqual([1, 4, 4, 7], [attackers.turns_to_take(hp, played)
                                        for hp in (hit, hit + 1, 2 * hit, 2 * hit + 1)])

    def test_a_grade_waits_for_the_first_turn_of_its_spell(self):
        played = bites(bite([row(100)], cost=9, cooldown=2))
        hit = int(round(played.casts[0][0].now))
        self.assertEqual([3, 4], [attackers.turns_to_take(hp, played) for hp in (hit, hit + 1)])

    def test_a_grade_that_deals_nothing_or_waits_past_the_cap_says_nothing(self):
        self.assertIsNone(attackers.turns_to_take(100, bites()))
        self.assertIsNone(attackers.turns_to_take(100, bites(bite([row(100)], cooldown=63))))

    def test_a_poison_of_a_grade_counts_from_its_next_turn_and_a_trigger_never(self):
        for when, expected in ((TURN_BEGIN, 2), (TURN_END, 2), (TRIGGER, 3)):
            played = bites(bite([row(50), row(50, when=when)], cost=9))
            hit = int(round(played.casts[0][0].now))
            with self.subTest(when=when):
                self.assertEqual(expected, attackers.turns_to_take(3 * hit, played))


class ThePanelTests(SimpleTestCase):

    def setUp(self):
        for clean in (caches['best_turn'].clear, lambda: set_current_game_version('dofus3')):
            self.addCleanup(clean)
        caches['best_turn'].clear()
        for patch in turn_patches():
            patch.start()
            self.addCleanup(patch.stop)

    def _answer(self, version, hp, kind='custom', language='en'):
        set_current_game_version(version)
        char, solution = fake_build(version, 1, 'Build A', *BUILDS['A'])
        if kind == 'build':
            other = fake_build(version, 2, 'Build B', *BUILDS['B'])
            target = build_target(*other, version, 'b2')
        else:
            target = Target(version=version, kind='custom', ref=('c',), hp=hp, percent=(0,) * 5, label='Dummy')
        request = RequestFactory().post('/best_combo/', {'target': 'x', 'pushback': 'false'})
        request.game_version = version
        with mock.patch.object(spells_view, 'get_solution', return_value=solution), \
                mock.patch('chardata.targets.read_target', return_value=(target, '')), \
                translation.override(language):
            return json.loads(spells_view._best_combo_response(request, char).content)

    def test_one_turn_is_enough_exactly_when_the_turn_shown_takes_all_the_hp(self):
        for version in ('dofus2', 'touch', 'retro'):
            with mock.patch('chardata.spell_reference._rank_of', return_value=None):
                total = self._answer(version, 10 ** 6)['best_combo']['total']
                with self.subTest(version=version):
                    for hp, one, share in ((total, True, 100), (total + 1, False, 99)):
                        combo = self._answer(version, hp)['best_combo']
                        self.assertEqual((total, share), (combo['total'], combo['target']['hp_share']))
                        self.assertEqual(one, combo['turns']['count'] == 1)

    def test_a_second_request_reads_the_count_it_kept(self):
        first = self._answer('dofus3', 9000)
        with mock.patch.object(spells_view, 'turns_of_casts', side_effect=AssertionError):
            self.assertEqual(first, self._answer('dofus3', 9000))

    def test_a_build_gets_both_counts_and_the_note_once(self):
        answer = self._answer('dofus3', None, kind='build')
        self.assertIn('its HP', answer['best_combo']['turns']['text'])
        self.assertIn('your HP', answer['their_turn']['turns']['text'])
        self.assertEqual(1, answer['best_combo']['not_counted'].count(str(TURNS_NOTE)))

    def test_a_target_without_hp_shows_no_count_and_no_note(self):
        combo = self._answer('dofus3', None)['best_combo']
        self.assertIsNone(combo['turns'])
        self.assertNotIn(str(TURNS_NOTE), combo['not_counted'])

    def test_a_turn_that_leaves_some_hp_never_shows_a_hundred_percent(self):
        self.assertEqual([99, 100, 101, None], [share_of_hp(total, hp) for total, hp in (
            (999, 1000), (1000, 1000), (1010, 1000), (5, None))])

    def test_each_language_words_one_turn_several_and_more_than_the_cap(self):
        english = {(turns, on_you): turns_field(turns, on_you)['text']
                   for turns in (1, 4, MORE) for on_you in (False, True)}
        self.assertEqual(6, len(set(english.values())))
        for language in LANGUAGES:
            with translation.override(language):
                for (turns, on_you), text in english.items():
                    with self.subTest(language=language, turns=turns, on_you=on_you):
                        shown = turns_field(turns, on_you)['text']
                        self.assertNotEqual(text, shown)
                        self.assertIn(str(min(turns, MAX_TURNS)), shown)
                self.assertNotEqual('Turn counts', str(TURNS_NOTE)[:11])
