# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The swap list is in the order of the weights objective of the whole set with each item worn."""
import json
from unittest import mock

from django.core.cache import cache

from chardata import item_exchange
from chardata.min_stats import set_max_stats
from chardata.solution import get_solution, set_minimal_solution
from chardata.solution_scores import project_build_score
from chardata.tests_the_build_score_is_the_objective_the_search_maximises import (
    ABYSSAL_DOFUS, MAJOR_VIGOUR, OBSERVER, VERDANT_DOFUS, _ABuild)
from fashionistapulp.model import MAXIMUM_TRUNCATE
from fashionistapulp.structure import get_structure, set_current_game_version


class _ASwapList(_ABuild):

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)

    def wear(self, char, *item_ids, **points):
        set_minimal_solution(char, self.minimal(char, *item_ids, **points))
        cache.clear()

    def listed(self, char, slot, **posted):
        """The ids of the items a page of the list shows, in order."""
        prefix = '' if char.game_version == 'dofus3' else '/' + char.game_version
        data = dict({'slot': slot, 'page': '1', 'stat_filters_json': '[]', 'order_by_stat': 'true'}, **posted)
        response = self.client.post('%s/itemexchange/%d/' % (prefix, char.pk), data)
        self.assertEqual(200, response.status_code)
        return [item['id'] for item in json.loads(response.content)['items']]

    def score_with(self, char, item_id, slot):
        """The build score once the item is worn and the set stored."""
        worn = char.minimal_solution
        prefix = '' if char.game_version == 'dofus3' else '/' + char.game_version
        response = self.client.post('%s/exchange/%d/' % (prefix, char.pk), {'itemName': item_id, 'slot': slot})
        self.assertEqual(200, response.status_code)
        char.refresh_from_db()
        set_current_game_version(char.game_version)
        score = project_build_score(char, get_solution(char)).total
        type(char).objects.filter(pk=char.pk).update(minimal_solution=worn)
        char.refresh_from_db()
        return score

    def set_pieces(self, version):
        """A hat and a cloak of one set with a Strength bonus at two pieces, and the set's id."""
        structure = get_structure(version)
        for item_set in structure.sets_list:
            kinds = {}
            for item_id in item_set.items:
                item = structure.get_item_by_id(item_id)
                if item is not None and not item.removed and item.level <= 200:
                    kinds.setdefault(structure.get_type_name_by_id(item.type), item)
            if {'Hat', 'Cloak'} <= set(kinds) and item_set.bonus_per_num_items.get(2, {}).get('str', 0) > 0:
                return kinds['Hat'], kinds['Cloak'], item_set.id
        self.fail('no such set')


class TheListIsInTheOrderOfTheScoreTests(_ASwapList):

    def test_each_row_scores_no_less_than_the_next_once_worn_on_every_version(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            char = self.build(version, ap=2000, mp=1000, pow=10, str=10, vit=1, range=300)
            _hat, cloak, _set = self.set_pieces(version)
            self.wear(char, cloak.id, str=300)
            for slot in ('dofus1', 'hat', 'ring1'):
                with self.subTest(version=version, slot=slot):
                    scores = [self.score_with(char, item_id, slot) for item_id in self.listed(char, slot)[:8]]
                    self.assertEqual(sorted(scores, reverse=True), scores)

    def test_an_item_ahead_by_its_effect_is_listed_above_one_ahead_on_its_own_stats(self):
        char = self.build(ap=2000, mp=1000, pow=10)
        self.wear(char, OBSERVER)
        order = self.pair(char, ABYSSAL_DOFUS, MAJOR_VIGOUR)
        self.assertEqual([ABYSSAL_DOFUS, MAJOR_VIGOUR], order)

    def test_range_past_a_counts_up_to_maximum_ranks_an_item_no_higher(self):
        char = self.build(range=1000, pow=10)
        set_max_stats(char, {'Range': {'value': 0, 'mode': MAXIMUM_TRUNCATE}})
        self.wear(char, OBSERVER)
        self.assertEqual([MAJOR_VIGOUR, VERDANT_DOFUS], self.pair(char, MAJOR_VIGOUR, VERDANT_DOFUS))

    def pair(self, char, *wanted):
        """The wanted items in the order the whole list has them."""
        set_current_game_version('dofus3')
        kind = get_structure().get_type_name_by_id(get_structure().get_item_by_id(wanted[0]).type)
        rows = item_exchange._order_items(kind, char, None, [], None, None,
                                          item_exchange._set_value(char, 'dofus1', True, None))
        return [item.id for item in rows if item.id in wanted]

    def test_each_branch_of_an_or_item_has_its_own_rank_and_keeps_the_source_of_the_item(self):
        char = self.build(ap=2000, mp=1000, pow=10)
        self.wear(char, OBSERVER)
        branches = get_structure('dofus3').get_or_item_by_name('Gelano')
        self.assertEqual(sorted(len(piece.stats) for piece in branches), [1, 2])
        rows = item_exchange._order_items('Ring', char, None, [], None, None,
                                          item_exchange._set_value(char, 'ring1', True, None))
        ids = [item.id for item in rows]
        more, less = sorted(branches, key=lambda piece: -len(piece.stats))
        self.assertGreater(ids.index(less.id), ids.index(more.id) + 1)
        with mock.patch.object(item_exchange, 'get_source_ankama_ids',
                               return_value={'craftable': {branches[0].ankama_id}}):
            kept = item_exchange._apply_source_filter(rows, 'craftable')
        self.assertEqual([more.id, less.id], [item.id for item in kept])


class TheSetBonusBoxTests(_ASwapList):

    def values(self, set_bonuses):
        """{item id: how much more the list gives it than an empty set bonus would} of the set's hat and a plain one."""
        char = self.build(str=1)
        hat, cloak, set_id = self.set_pieces('dofus3')
        self.wear(char, cloak.id)
        structure = get_structure()
        plain = next(item for item in structure.get_unique_items_by_type_and_level('Hat', 200)
                     if item.set is None and not item.removed and item.name not in structure.or_items)
        value = item_exchange._set_value(char, 'hat', set_bonuses, None)
        own = {item.id: item_exchange._rate(structure, item, {'str': 1}) for item in (hat, plain)}
        bonus = structure.get_set_by_id(set_id).bonus_per_num_items[2]['str']
        return (value(hat) - own[hat.id]) - (value(plain) - own[plain.id]), bonus

    def test_ticked_the_bonus_of_the_set_counts_once(self):
        gained, bonus = self.values(True)
        self.assertEqual(bonus, gained)

    def test_unticked_the_bonus_of_the_set_counts_for_nothing(self):
        gained, _bonus = self.values(False)
        self.assertEqual(0, gained)

    def test_the_list_counts_the_bonuses_until_the_box_is_unticked(self):
        char = self.build(str=1)
        self.wear(char, self.set_pieces('dofus3')[1].id)
        with mock.patch.object(item_exchange, '_set_value', wraps=item_exchange._set_value) as read:
            self.listed(char, 'hat')
            self.listed(char, 'hat', set_bonuses='false')
        self.assertEqual([True, False], [call.args[2] for call in read.call_args_list])


class ALongListTests(_ASwapList):

    def test_past_the_most_ordered_the_rest_follows_and_no_item_is_lost(self):
        char = self.build(ap=2000, mp=1000, pow=10)
        self.wear(char, OBSERVER)
        value = item_exchange._set_value(char, 'dofus1', True, None)
        whole = item_exchange._order_items('Dofus', char, None, [], None, None, value)
        with mock.patch.object(item_exchange, 'MOST_ORDERED_ON_THE_SET', 60):
            cut = item_exchange._order_items('Dofus', char, None, [], None, None, value)
        values = [value(item) for item in cut[:60]]
        self.assertEqual(sorted(values, reverse=True), values)
        self.assertCountEqual([item.id for item in whole], [item.id for item in cut])

    def test_only_retro_weapons_are_past_it(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            structure = get_structure(version)
            longest = {kind: len(structure.get_unique_items_by_type_and_level(kind, 200))
                       for kind in structure.types[200]}
            past = {kind for kind, count in longest.items() if count > item_exchange.MOST_ORDERED_ON_THE_SET}
            self.assertEqual({'Weapon'} if version == 'retro' else set(), past, version)


class WhereTheListReadsNoSetTests(_ASwapList):

    def test_the_hits_order_and_a_build_without_solution_never_price_a_set(self):
        char = self.build(str=1)
        with mock.patch.object(item_exchange, '_set_value', side_effect=AssertionError):
            self.listed(char, 'hat')
            self.wear(char, OBSERVER)
            self.listed(char, 'weapon', order_by_stat='false')

    def test_a_dracorune_copy_is_listed_only_when_the_set_is_worth_more_with_it(self):
        char = self.build('beta', str=1, int=3)
        self.wear(char)
        runes = item_exchange.readable_runes('beta')
        value = item_exchange._set_value(char, 'ring1', True, None)
        rows = item_exchange._order_items('Ring', char, None, [], runes, None, value)
        copies = [row for row in rows if isinstance(row, item_exchange.DracoruneCopy)]
        self.assertTrue(copies)
        for copy in copies[:20]:
            self.assertGreater(value(copy.item, (copy.dracorune_key, runes)), value(copy.item))
