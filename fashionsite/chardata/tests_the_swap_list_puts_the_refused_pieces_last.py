# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The swap list puts the items the build excludes and the pieces the game refuses beside the worn ones after every other one, and its messages name things in the language of the page."""
import json
from unittest import mock

from chardata import item_exchange
from chardata.lock_forbid import get_default_exclusions, set_exclusions_list_and_check_inclusions
from chardata.min_stats import set_min_stats
from chardata.solution import get_solution
from chardata.tests_the_swap_list_is_in_the_order_of_the_build_score import _ASwapList
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE
from fashionistapulp.game_versions import get_game_version
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
RUNE_VERSIONS = ('dofus3', 'beta')


class _AFullSwapList(_ASwapList):

    def whole(self, char, slot, language='', **posted):
        """[(item id, row key, whether the card refuses it, its violations)] of every page, in order."""
        prefix = language + ('' if char.game_version == 'dofus3' else '/' + char.game_version)
        rows, page, last = [], 1, 1
        while page <= last:
            response = self.client.post('%s/itemexchange/%d/' % (prefix, char.pk), dict(
                {'slot': slot, 'page': page, 'stat_filters_json': '[]', 'order_by_stat': 'true'}, **posted))
            self.assertEqual(200, response.status_code)
            answer = json.loads(response.content)
            for item in answer['items']:
                key = str(item.get('row_key') or item['id'])
                violations = answer['violations'][key]
                rows.append((item['id'], key, any(one['cant_equip'] for one in violations), violations))
            page, last = page + 1, answer['max_page']
        set_current_game_version(char.game_version)
        return rows

    def assert_refused_last(self, char, slot, refused_ids, **posted):
        """The refused rows are exactly those ids, all at the end, each group in the order of the score."""
        set_exclusions_list_and_check_inclusions(char, [])
        rows = self.whole(char, slot, **posted)
        refused = [row[2] for row in rows]
        self.assertEqual(sorted(refused), refused)
        self.assertEqual(set(refused_ids), {row[0] for row in rows if row[2]})
        if not posted:
            value = item_exchange._set_value(char, slot, True, None)
            structure = get_structure()
            for group in (False, True):
                values = [value(structure.get_item_by_id(row[0])) for row in rows if row[2] is group]
                self.assertEqual(sorted(values, reverse=True), values)
        return rows

    def catalogue(self, version, kind, level, wanted=lambda item: True):
        structure = get_structure(version)
        return [item for item in structure.get_unique_items_by_type_and_level(kind, level)
                if not item.removed and item.name not in structure.or_items and wanted(item)]


class TheRefusedPiecesComeLastTests(_AFullSwapList):

    def test_a_dofus_worn_in_another_slot_is_after_every_wearable_one(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.build(version, 110, vit=1, pow=10)
                strongest = max(self.catalogue(version, 'Dofus', 110, lambda item: not item.weird_conditions['prysmaradite']),
                                key=lambda item: item_exchange._rate(get_structure(version), item, {'vit': 1, 'pow': 10}))
                self.wear(char, strongest.id)
                free = next(one.slot for one in get_solution(char).item_list
                            if SLOT_NAME_TO_TYPE[one.slot] == 'Dofus' and not one.item_added)
                self.assert_refused_last(char, free, [strongest.id])

    def test_a_ring_worn_on_the_other_hand_is_last_unless_the_version_doubles_a_ring_without_a_set(self):
        for version in VERSIONS:
            for of_a_set in (True, False):
                with self.subTest(version=version, of_a_set=of_a_set):
                    char = self.build(version, 60, vit=1, str=1)
                    ring = max(self.catalogue(version, 'Ring', 60, lambda item: bool(item.set) is of_a_set),
                               key=lambda item: item_exchange._rate(get_structure(version), item, {'vit': 1, 'str': 1}))
                    doubles = not of_a_set and get_game_version(version).rings_can_double
                    self.wear(char, ring.id)
                    free = next(one.slot for one in get_solution(char).item_list
                                if SLOT_NAME_TO_TYPE[one.slot] == 'Ring' and not one.item_added)
                    self.assert_refused_last(char, free, [] if doubles else [ring.id])

    def test_a_touch_emblem_worn_in_the_other_slot_is_last(self):
        char = self.build('touch', 200, vit=1, str=1)
        emblem = max(item_exchange._wearable_by_the_build(char, self.catalogue('touch', 'Emblem', 200)),
                     key=lambda item: item_exchange._rate(get_structure('touch'), item, {'vit': 1, 'str': 1}))
        self.wear(char, emblem.id)
        free = next(one.slot for one in get_solution(char).item_list
                    if SLOT_NAME_TO_TYPE[one.slot] == 'Emblem' and not one.item_added)
        self.assert_refused_last(char, free, [emblem.id])

    def test_beside_a_prysmaradite_every_other_one_is_last(self):
        for version in ('dofus3', 'beta', 'dofus2'):
            with self.subTest(version=version):
                crystals = self.catalogue(version, 'Dofus', 200, lambda item: item.weird_conditions['prysmaradite'])
                self.assertGreater(len(crystals), 1)
                char = self.build(version, 200, vit=1, pow=10)
                self.wear(char, crystals[0].id)
                self.assert_refused_last(char, 'dofus2', [item.id for item in crystals])

    def test_the_dracorune_copy_of_a_refused_ring_is_last_too(self):
        for version in RUNE_VERSIONS:
            with self.subTest(version=version):
                char = self.build(version, 60, str=1, int=3)
                structure = get_structure(version)
                runes = item_exchange.readable_runes(version)
                signature = tuple(item_exchange.dracorune_signature(version) or ())
                ring = next(item for item in self.catalogue(version, 'Ring', 60, lambda item: item.set)
                            if item_exchange._best_variant(structure, item, {'str': 1, 'int': 3}, runes, signature))
                self.wear(char, ring.id)
                free = next(one.slot for one in get_solution(char).item_list
                            if SLOT_NAME_TO_TYPE[one.slot] == 'Ring' and not one.item_added)
                rows = self.assert_refused_last(char, free, [ring.id], dracorune_variants='true')
                self.assertEqual(2, sum(row[0] == ring.id for row in rows))

    def test_no_weapon_can_be_refused_so_the_hits_order_needs_no_group(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual([], self.catalogue(version, 'Weapon', 200,
                                                    lambda item: item.weird_conditions['prysmaradite']))
        self.assertEqual(['weapon'], [slot for slot, kind in SLOT_NAME_TO_TYPE.items() if kind == 'Weapon'])


class TheItemsTheBuildExcludesTests(_AFullSwapList):

    def test_they_come_after_every_item_it_allows_and_stay_in_the_list(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.build(version, 200, vit=1, str=1)
                self.wear(char)
                default = set(get_default_exclusions(char))
                set_exclusions_list_and_check_inclusions(char, [])
                before = [row[0] for row in self.whole(char, 'ring1')]
                excluded = set(before[:3]) | default & set(before)
                set_exclusions_list_and_check_inclusions(char, sorted(excluded))
                for item_id in sorted(excluded):
                    excluded.update(get_structure(version).get_rows_of_the_same_item(item_id))
                after = [row[0] for row in self.whole(char, 'ring1')]
                self.assertEqual([one for one in before if one not in excluded]
                                 + [one for one in before if one in excluded], after)

    def test_a_piece_worn_on_the_other_hand_is_after_them(self):
        char = self.build('dofus3', 60, vit=1, str=1)
        worn, excluded = self.catalogue('dofus3', 'Ring', 60, lambda item: item.set)[:2]
        self.wear(char, worn.id)
        set_exclusions_list_and_check_inclusions(char, [excluded.id])
        free = next(one.slot for one in get_solution(char).item_list
                    if SLOT_NAME_TO_TYPE[one.slot] == 'Ring' and not one.item_added)
        self.assertEqual([excluded.id, worn.id], [row[0] for row in self.whole(char, free)][-2:])

    def test_an_excluded_weapon_is_last_in_the_order_of_the_hits_too(self):
        char = self.build('dofus3', 40, str=1)
        self.wear(char)
        first = self.whole(char, 'weapon', order_by_stat='false')[0][0]
        set_exclusions_list_and_check_inclusions(char, [first])
        self.assertEqual(first, self.whole(char, 'weapon', order_by_stat='false')[-1][0])


class TheMessagesSpeakTheLanguageOfThePageTests(_AFullSwapList):

    def test_the_piece_already_worn_has_the_name_of_the_page(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.build(version, 110, vit=1)
                worn = next(item for item in self.catalogue(version, 'Dofus', 110)
                            if item.localized_names.get('fr', item.name) != item.name)
                self.wear(char, worn.id)
                free = next(one.slot for one in get_solution(char).item_list
                            if SLOT_NAME_TO_TYPE[one.slot] == 'Dofus' and not one.item_added)
                for language, name in (('/fr', worn.localized_names['fr']), ('', worn.name)):
                    row = next(row for row in self.whole(char, free, language) if row[0] == worn.id)
                    self.assertEqual([name], [one['item_name'] for one in row[3]
                                              if one['condition_type'] == 'repeated'])

    def test_an_or_item_worn_twice_is_named_as_the_page_names_its_piece(self):
        char = self.build(str=1)
        branches = get_structure('dofus3').get_or_item_by_name('Gelano')
        self.wear(char)
        solution = get_solution(char)
        worn = [solution.place_item(piece, slot) for piece, slot in zip(branches, ('ring1', 'ring2'))]
        for piece in worn:
            piece.localized_name = 'Invented name'
        with mock.patch.object(type(solution), '_worn_only_once', return_value=True):
            repeated = solution._get_repeat_violations(get_structure().get_type_id_by_name('Ring'))
            on_the_piece = [one for one in solution.get_violations_on_item(worn[0])
                            if one.condition_type == 'repeated']
            self.assertEqual([True, True, False], [solution.refused_in('ring1')(piece) for piece in (
                *branches, next(iter(self.catalogue('dofus3', 'Ring', 200))))])
        self.assertEqual(['Invented name'], [one.item_name for one in repeated])
        self.assertEqual(1, len(on_the_piece))

    def test_a_capped_resistance_minimum_names_the_resistance_in_the_language_of_the_page(self):
        char = self.build(str=1)
        set_min_stats(char, {'adv_mins': {'Sum of all % Resists': 900}})
        structure = get_structure('dofus3')
        fire = structure.get_stat_by_name('% Fire Resist').id
        best = {}
        for item in structure.get_available_items_list():
            kind = structure.get_type_name_by_id(item.type)
            given = dict(item.stats).get(fire, 0)
            if item.level <= 200 and kind not in ('Dofus', 'Weapon', 'Ring') and given > best.get(kind, (0, 0))[0]:
                best[kind] = (given, item.id)
        self.assertGreater(sum(given for given, _id in best.values()), 60)
        self.wear(char, *(item_id for _given, item_id in best.values()))
        shown = next(one['stat_name'] for row in self.whole(char, 'dofus1', '/fr', search_term='turquoise')
                     for one in row[3] if 'Somme' in one['stat_name'] or 'sum' in one['stat_name'].lower())
        self.assertIn('% R\u00e9sistance Feu', shown)
        self.assertNotIn('Resist:', shown)
        self.assertNotIn('capped', shown)
