# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Unless the box is unticked, the swap list ranks each item on its own stats plus the set bonuses the build gains or loses by wearing it."""

import pickle
from collections import Counter
from types import SimpleNamespace
from unittest import mock

from django.test import RequestFactory, SimpleTestCase

from chardata import item_exchange
from chardata.util import get_picker_cache_key

STATS = {1: 'vit', 2: 'str'}
SETS = {
    10: SimpleNamespace(id=10, bonus_per_num_items={2: {'str': 30}, 3: {'str': 60}}),
    20: SimpleNamespace(id=20, bonus_per_num_items={2: {'vit': 50}}),
}


def an_item(item_id, strength, set_id=None):
    return SimpleNamespace(id=item_id, name='Invented %d' % item_id, stats=[(2, strength)],
                           set=set_id, removed=False)


STANDALONE = an_item(1, 40)
SET_HAT = an_item(2, 35, 10)
WEAK_SET_HAT = an_item(3, 20, 10)
RING_OF_20 = an_item(4, 10, 20)
PLAIN_RING = an_item(5, 12)


class InventedStructure:
    or_items = ()

    def __init__(self, items):
        self.items = items

    def get_unique_items_by_type_and_level(self, _type_name, _level):
        return list(self.items)

    def get_stat_by_id(self, stat_id):
        return SimpleNamespace(key=STATS[stat_id])

    def get_set_by_id(self, set_id):
        return SETS.get(set_id)


def a_worn(slot, set_id, added=True):
    return SimpleNamespace(slot=slot, set=set_id, item_added=added)


class TheOrderTests(SimpleTestCase):

    weights = {'str': 1}

    def ordered(self, items, set_context=None):
        char = SimpleNamespace(level=200, stats_weight=pickle.dumps(self.weights),
                               game_version='dofus3', id=None)
        with mock.patch.object(item_exchange, 'get_structure',
                               return_value=InventedStructure(items)):
            return [item.id for item in item_exchange._order_items(
                'Hat', char, None, [], None, set_context)]

    def test_without_the_box_the_own_stats_decide(self):
        self.assertEqual([1, 2], self.ordered([SET_HAT, STANDALONE]))

    def test_an_item_completing_a_set_beats_a_slightly_better_standalone_one(self):
        # A cloak of set 10 is worn, the hat is not a set piece
        self.assertEqual([2, 1], self.ordered([STANDALONE, SET_HAT], (Counter({10: 1}), None)))

    def test_replacing_a_set_piece_loses_its_bonus(self):
        # Hat and cloak of set 10 worn: the standalone hat breaks the pair
        context = (Counter({10: 2}), 10)
        self.assertEqual([1, 3], self.ordered([STANDALONE, WEAK_SET_HAT]))
        self.assertEqual([3, 1], self.ordered([STANDALONE, WEAK_SET_HAT], context))


class TheGainTests(SimpleTestCase):

    def gain(self, item, counts, removed, weights=None):
        return item_exchange._set_bonus_gain(InventedStructure(()), item,
                                             weights or {'str': 1, 'vit': 1},
                                             (Counter(counts), removed))

    def test_the_gain_is_the_bonus_at_the_new_count_minus_the_old(self):
        self.assertEqual(30, self.gain(SET_HAT, {10: 1}, None))
        self.assertEqual(30, self.gain(SET_HAT, {10: 2}, None))
        self.assertEqual(-30, self.gain(STANDALONE, {10: 2}, 10))
        self.assertEqual(-30, self.gain(STANDALONE, {10: 3}, 10))

    def test_a_single_piece_gives_no_bonus(self):
        self.assertEqual(0, self.gain(SET_HAT, {}, None))
        self.assertEqual(0, self.gain(STANDALONE, {10: 1}, 10))

    def test_a_piece_of_the_same_set_changes_nothing(self):
        self.assertEqual(0, self.gain(WEAK_SET_HAT, {10: 2}, 10))

    def test_moving_from_one_set_to_another_counts_both(self):
        self.assertEqual(50 - 30, self.gain(RING_OF_20, {10: 2, 20: 1}, 10))

    def test_two_rings_of_one_set_lose_their_bonus_to_a_plain_ring_only(self):
        self.assertEqual(0, self.gain(RING_OF_20, {20: 2}, 20))
        self.assertEqual(-50, self.gain(PLAIN_RING, {20: 2}, 20))

    def test_unweighted_bonuses_count_for_nothing(self):
        self.assertEqual(0, self.gain(RING_OF_20, {20: 1}, None, {'str': 1}))

    def test_a_dracorune_copy_counts_its_items_set(self):
        copy = item_exchange.DracoruneCopy(SET_HAT, 'element:str>int')
        self.assertEqual(30, self.gain(copy, {10: 1}, None))


class TheContextTests(SimpleTestCase):

    def context(self, solution, slot='hat'):
        with mock.patch.object(item_exchange, 'get_solution', return_value=solution):
            return item_exchange._set_context(SimpleNamespace(), slot)

    def test_only_worn_pieces_count_and_the_slot_s_set_is_read(self):
        solution = SimpleNamespace(item_list=[
            a_worn('hat', 10), a_worn('cloak', 10), a_worn('ring1', 20),
            a_worn('ring2', 20), a_worn('belt', None), a_worn('boots', 30, added=False)])
        counts, removed = self.context(solution)
        self.assertEqual(Counter({10: 2, 20: 2}), counts)
        self.assertEqual(10, removed)
        self.assertEqual(20, self.context(solution, 'ring2')[1])
        self.assertIsNone(self.context(solution, 'boots')[1])

    def test_no_solution_no_context(self):
        self.assertIsNone(self.context(None))


class WhenTheListCountsThemTests(SimpleTestCase):

    def counts(self, posted, slot='hat', order_by_stats='true', solved=True):
        request = RequestFactory().post('/itemexchange/1/', posted)
        char = SimpleNamespace(minimal_solution=b'solved' if solved else b'')
        return item_exchange._counts_set_bonuses(request, char, slot, order_by_stats)

    def test_unless_the_box_is_unticked(self):
        self.assertTrue(self.counts({'set_bonuses': 'true'}))
        self.assertFalse(self.counts({'set_bonuses': 'false'}))
        self.assertTrue(self.counts({}))

    def test_never_without_a_solution(self):
        self.assertFalse(self.counts({'set_bonuses': 'true'}, solved=False))

    def test_never_for_the_weapons_ordered_by_hits(self):
        self.assertFalse(self.counts({'set_bonuses': 'true'}, 'weapon', 'false'))
        self.assertTrue(self.counts({'set_bonuses': 'true'}, 'weapon', 'true'))

    def test_the_cache_key_of_the_counted_list_is_its_own(self):
        plain = get_picker_cache_key(7, 1, '', 'true', '[]')
        self.assertEqual(plain, get_picker_cache_key(7, 1, '', 'true', '[]', False, False))
        counted = get_picker_cache_key(7, 1, '', 'true', '[]', False, True)
        self.assertNotEqual(plain, counted)
        self.assertNotEqual(get_picker_cache_key(7, 1, '', 'true', '[]', True, False),
                            get_picker_cache_key(7, 1, '', 'true', '[]', True, True))


class TheListOrderedOnTheSetIsCachedPerSlotTests(SimpleTestCase):
    """The two ring slots replace different pieces, so their lists differ."""

    def key(self, worn_in, set_bonuses=True):
        return get_picker_cache_key(7, 1, '', 'true', '[]', False, set_bonuses, worn_in)

    def test_each_ring_slot_has_its_own_list_with_or_without_the_bonuses(self):
        for set_bonuses in (True, False):
            self.assertNotEqual(self.key(('ring1', None), set_bonuses), self.key(('ring2', None), set_bonuses))

    def test_other_rolls_have_their_own_list(self):
        self.assertNotEqual(self.key(('ring1', None)), self.key(('ring1', {5: {2: 40}})))
        self.assertNotEqual(self.key(('ring1', {5: {2: 41}})), self.key(('ring1', {5: {2: 40}})))
