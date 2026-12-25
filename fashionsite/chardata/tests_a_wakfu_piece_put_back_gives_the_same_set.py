# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A piece swapped then swapped back gives the set the build had, to the last rune and total."""

import collections
import pickle
from unittest import mock

from chardata import wakfu_enchant, wakfu_search, wakfu_solution
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution, pieces
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_slots import BLOCKED_BY_TWO_HANDED, TWO_HANDED_FLAG

HISTORY = ('earlier', 'pushed_out')


def facts(solution):
    return {name: getattr(solution, name) for name in vars(wakfu_solution.WakfuSolution)
            if not name.startswith('_') and name not in HISTORY + ('proven',)}


class AWakfuPiecePutBackGivesTheSameSetTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.solves = collections.Counter()
        solving = mock.patch.object(wakfu_search.Search, 'run', autospec=True,
                                    side_effect=self.solved)
        solving.start()
        self.addCleanup(solving.stop)

    def solved(self, asked, _deadline, origin=wakfu_solution.SEARCH, locked=(), minimums=None,
               **_changes):
        """A set of the locked pieces, never the same twice."""
        self.solves['run'] += 1
        turn = self.solves['run']
        return make_solution(
            asked.char, item_per_slot={place: ident for ident, place in locked}, origin=origin,
            runes={'HEAD': ((turn, 1, 1, 3, False),)}, totals={'ap': 9, 'mp': turn}, value=turn)

    def others(self, position, count=1, wanted=lambda item: True):
        structure = get_structure('wakfu')
        fits = structure.get_type_positions()
        found = [one.id for one in structure.get_available_items_list()
                 if (one.type, position) in fits and one.level <= self.char.level
                 and one.id != self.stored.item_per_slot.get(position)
                 and not {'relic', 'epic'} & set(one.flags or ()) and wanted(one)]
        self.assertGreaterEqual(len(found), count)
        return found[:count]

    def swap(self, slot, item_id):
        if item_id is None:
            answer = self.client.post(self.path('remove'), {'slot': slot})
        else:
            answer = self.client.post(self.path('exchange'), {'slot': slot, 'item_id': item_id})
        return self.held(), answer['Location']

    def test_each_slot_comes_back_as_it_was(self):
        for slot, worn in pieces().items():
            for item_id in (*self.others(slot), None):
                with self.subTest(slot=slot, item_id=item_id):
                    changed, said = self.swap(slot, item_id)
                    self.assertNotEqual(facts(self.stored), facts(changed))
                    self.assertIn('changed' if item_id else 'removed', said)
                    solves = self.solves['run']
                    back, said = self.swap(slot, worn)
                    self.assertEqual(facts(self.stored), facts(back))
                    self.assertIn('put_back', said)
                    again, _said = self.swap(slot, item_id)
                    self.assertEqual(facts(changed), facts(again))
                    self.swap(slot, worn)
                    self.assertEqual(solves, self.solves['run'])

    def test_several_swaps_undone_in_any_order_end_on_the_first_set(self):
        for order in (('BELT', 'NECK', 'HEAD'), ('HEAD', 'BELT', 'NECK')):
            with self.subTest(order=order):
                for slot in ('HEAD', 'NECK', 'BELT'):
                    self.swap(slot, self.others(slot)[0])
                for slot in order:
                    last, _said = self.swap(slot, self.stored.item_per_slot[slot])
                self.assertEqual(facts(self.stored), facts(last))

    def test_the_first_set_stays_after_more_changes_than_are_kept(self):
        for item_id in self.others('HEAD', wakfu_solution.EARLIER_KEPT + 5):
            self.swap('HEAD', item_id)
        self.assertEqual(wakfu_solution.EARLIER_KEPT + 1, len(self.held().earlier))
        back, _said = self.swap('HEAD', self.stored.item_per_slot['HEAD'])
        self.assertEqual(facts(self.stored), facts(back))

    def test_an_off_hand_comes_back_with_the_one_handed_weapon(self):
        def two_handed(item):
            return TWO_HANDED_FLAG in (item.flags or ())

        one_hander = self.others('FIRST_WEAPON', wanted=lambda item: not two_handed(item))[0]
        self.stored = make_solution(self.char, item_per_slot={
            **pieces(), 'FIRST_WEAPON': one_hander,
            BLOCKED_BY_TWO_HANDED: self.others(BLOCKED_BY_TWO_HANDED)[0]})
        set_minimal_solution(self.char, self.stored)
        changed, _said = self.swap('FIRST_WEAPON',
                                   self.others('FIRST_WEAPON', wanted=two_handed)[0])
        self.assertNotIn(BLOCKED_BY_TWO_HANDED, changed.item_per_slot)
        self.swap('BELT', self.others('BELT')[0])
        self.swap('FIRST_WEAPON', one_hander)
        back, _said = self.swap('BELT', self.stored.item_per_slot['BELT'])
        self.assertEqual(facts(self.stored), facts(back))

    def test_the_changes_of_the_player_come_back_with_their_set(self):
        def edit(points):
            self.char.refresh_from_db()
            snap = wakfu_enchant.stored_result(self.char)
            wakfu_enchant.save(self.char, snap, wakfu_enchant.solver_choices(snap)._replace(
                aptitudes={1: points}))

        def edited():
            self.char.refresh_from_db()
            snap = wakfu_enchant.stored_result(self.char)
            return (wakfu_enchant.is_edited(self.char, snap)
                    and wakfu_enchant.choices_of(self.char, snap).aptitudes)

        mine, other = self.stored.item_per_slot['HEAD'], self.others('HEAD')[0]
        edit(3)
        self.swap('HEAD', other)
        self.assertFalse(edited())
        edit(5)
        self.swap('HEAD', mine)
        self.assertEqual({1: 3}, edited())
        self.swap('HEAD', other)
        self.assertEqual({1: 5}, edited())

    def test_older_game_data_or_another_level_search_again(self):
        mine, other = self.stored.item_per_slot['HEAD'], self.others('HEAD')[0]
        self.swap('HEAD', other)
        with mock.patch.object(wakfu_search, 'current_data_version', return_value='newer'):
            back, said = self.swap('HEAD', mine)
        self.assertNotEqual(facts(self.stored), facts(back))
        self.assertNotIn('put_back', said)

    def test_a_new_search_and_a_copy_for_someone_else_start_without_the_earlier_sets(self):
        self.swap('HEAD', self.others('HEAD')[0])
        self.assertTrue(self.held().earlier)
        copy = self.char
        wakfu_enchant.drop_the_story(copy)
        self.assertIsNone(wakfu_solution.read(copy).earlier)
        self.char.refresh_from_db()
        self.assertTrue(wakfu_search.keep(self.char, make_solution(self.char)))
        self.assertIsNone(self.held().earlier)

    def test_a_kept_set_holds_no_history_of_its_own(self):
        self.swap('HEAD', self.others('HEAD')[0])
        self.swap('NECK', self.others('NECK')[0])
        sizes = [len(held) for _pieces, held in self.held().earlier]
        self.assertLess(max(sizes), 2 * len(pickle.dumps(self.stored)))
        for _pieces, _held in self.held().earlier:
            found, _changes = wakfu_solution.earlier_set(self.held(), dict(_pieces))
            self.assertIsNone(found.earlier)


class AnOffHandAboveTheLevelStaysOutTests(ResultPageCase):
    def test_the_two_handed_weapon_still_comes_off(self):
        structure = get_structure('wakfu')
        fits = structure.get_type_positions()
        by_level = sorted((item for item in structure.get_available_items_list()
                           if not getattr(item, 'state_conditions', ())),
                          key=lambda one: (one.level, one.id))
        weapon = next(item for item in by_level if (item.type, 'FIRST_WEAPON') in fits
                      and TWO_HANDED_FLAG in (item.flags or ()))
        helmet = next(item for item in by_level if (item.type, 'HEAD') in fits)
        shield = next(item for item in by_level if (item.type, BLOCKED_BY_TWO_HANDED) in fits
                      and item.level > max(weapon.level, helmet.level, 20))
        self.char.level = shield.level - 1
        self.char.save()
        set_minimal_solution(self.char, make_solution(
            self.char, level=shield.level, pushed_out=shield.id,
            item_per_slot={'HEAD': helmet.id, 'FIRST_WEAPON': weapon.id}))
        answer = self.client.post(self.path('remove'), {'slot': 'FIRST_WEAPON'})
        self.assertIn('removed', answer['Location'])
        self.assertEqual({'HEAD': helmet.id}, self.held().item_per_slot)


class ASwapKeepsTheMinimumsTests(ResultPageCase):
    MINIMUMS = {'ap': 9, 'mp': 5}

    def swapped(self, answers, nearest):
        """[minimums of each solve] of a swap whose solves give those answers."""
        asked = []

        def run(_self, _deadline, minimums=None, locked=(), **_changes):
            asked.append(minimums)
            found = answers.pop(0)
            if isinstance(found, Exception):
                raise found
            return make_solution(self.char, item_per_slot={
                place: ident for ident, place in locked})

        self.char = self.with_minimums()
        with mock.patch.object(wakfu_search.Search, 'run', autospec=True, side_effect=run), \
                mock.patch.object(wakfu_search.wakfu_closest, 'nearest_minimums',
                                  return_value=nearest):
            self.client.post(self.path('remove'), {'slot': 'HEAD'})
        return asked

    def with_minimums(self):
        from chardata.wakfu_solution_for_tests import make_char
        char = make_char(self.owner, minimums=self.MINIMUMS)
        set_minimal_solution(char, make_solution(char))
        return char

    def test_the_swap_asks_the_minimums_a_set_of_these_pieces_can_keep(self):
        reachable = {'ap': 9, 'mp': 4}
        self.assertEqual([reachable], self.swapped([None], (reachable, None)))
        self.assertNotIn('HEAD', self.held().item_per_slot)

    def test_without_an_answer_with_the_minimums_the_swap_goes_on_without(self):
        none = wakfu_search.NoSet(wakfu_search.INFEASIBLE)
        self.assertEqual([self.MINIMUMS, None],
                         self.swapped([none, None], (self.MINIMUMS, None)))
        self.assertEqual([None], self.swapped([None], (None, 'infeasible')))
