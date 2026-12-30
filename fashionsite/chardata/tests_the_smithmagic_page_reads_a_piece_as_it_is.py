# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The smithmagic page reads a piece as it is: its saved losses, its doubled lines and its type."""
from types import SimpleNamespace

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from chardata.forgemagie_data import get_fm_stat
from chardata.forgemagie_view import MAGEABLE_TYPES, _item_payload
from chardata.models import InventoryFolder, InventoryItem
from chardata.smithmagic_script_for_tests import RING, run_on_smithmagic
from fashionistapulp.structure import get_structure

CURSED = dict(RING, stats=RING['stats'] + [
    {'key': 'agi', 'name': 'Agility', 'icon': '', 'value': -20, 'min': -30}])


class ASavedPieceTests(TestCase):

    def test_a_loss_line_shows_the_value_the_player_saved(self):
        page = self.client.get('/forgemagie/').content.decode('utf-8')
        body = "return $('fm-rows').children[2].querySelectorAll('input')[0].value;"
        self.assertEqual(-20, int(run_on_smithmagic(page, body, item=CURSED)))
        self.assertEqual(-27, int(run_on_smithmagic(page, body, item=CURSED, rolls={'agi': -27})))

    def test_the_search_of_the_owned_pieces_leaves_out_the_types_no_rune_goes_on(self):
        structure = get_structure('dofus3')
        def first(kind):
            return structure.get_unique_items_by_type_and_level(kind, max(structure.types))[0].id
        user = User.objects.create_user('mist-smith')
        folder = InventoryFolder.objects.create(user=user, name='Mist')
        kinds = sorted(structure.types[max(structure.types)])
        for kind in kinds:
            InventoryItem.objects.create(folder=folder, item_id=first(kind))
        self.client.force_login(user)
        found = self.client.get('/forgemagie/items/?inventory=1&q=').json()['items']
        self.assertGreater(len(kinds), len(MAGEABLE_TYPES))
        self.assertEqual({first(kind) for kind in MAGEABLE_TYPES}, {item['id'] for item in found})


class ADoubledLineTests(SimpleTestCase):

    def lines(self, first, second):
        structure = get_structure('dofus3')
        stat = structure.get_stat_by_key('agi')
        ring = structure.get_unique_items_by_type_and_level('Ring', max(structure.types))[0]
        item = SimpleNamespace(id=1, name=ring.name, or_name=ring.name, dofus_touch=ring.dofus_touch, level=1,
                               type=ring.type, flags=[], stats=[(stat.id, first), (stat.id, second)],
                               stat_ranges={stat.id: (4, 6)})
        return [(line['key'], line['value'], line['min'])
                for line in _item_payload(structure, item, 'en', 'Mist')['stats']]

    def test_two_lines_of_one_stat_are_read_as_their_sum(self):
        self.assertEqual([('agi', 12, 8)], self.lines(6, 6))

    def test_the_lowest_roll_is_unknown_when_the_two_lines_differ(self):
        self.assertEqual([('agi', 50, None)], self.lines(20, 30))


class TheDofus2PushRunesTests(SimpleTestCase):

    def test_the_strongest_push_runes_of_dofus_2_give_nine_and_those_of_dofus_3_ten(self):
        for key in ('pshdam', 'pshres'):
            self.assertEqual([1, 3, 9], [bonus for _tier, bonus in get_fm_stat('dofus2', key)['tiers']])
            self.assertEqual([1, 3, 10], [bonus for _tier, bonus in get_fm_stat('dofus3', key)['tiers']])
