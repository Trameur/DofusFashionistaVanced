# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A malus raised on the smithmagic page is saved at its value, 0 included, and comes back from the inventory."""
import json

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.forgemagie_data import MAGEABLE_TYPES
from chardata.forgemagie_view import _item_payload
from chardata.inventory_solver import get_inventory_stat_overrides
from chardata.models import InventoryFolder, InventoryItem
from chardata.smithmagic_script_for_tests import run_on_smithmagic
from chardata.tests_a_malus_line_is_planned_on_the_smithmagic_page import CURSED
from fashionistapulp.structure import get_structure

SENT = """
    function sent(prefix) {
        $(prefix + '-folder').value = '1';
        $(prefix + '-save').click();
        return JSON.parse(posted.pop().get('stats'));
    }
    function field(index, column) { return $('fm-rows').children[index].querySelectorAll('input')[column]; }
"""


class AMalusRollIsSavedTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('smith')
        self.client.force_login(self.user)

    def run_page(self, body, **options):
        options.setdefault('item', CURSED)
        return run_on_smithmagic(self.client.get('/forgemagie/').content.decode('utf-8'), SENT + body, **options)

    def test_the_workbench_saves_a_raised_malus_and_a_cancelled_one(self):
        self.assertEqual({'vit': 250, 'agi': -12, 'ap': -2, 'range': 0}, self.run_page("""
            type(field(1, 0), -12);
            type(field(3, 0), 0);
            return sent('fm-inv');"""))

    def test_the_session_saves_a_raised_malus_and_a_cancelled_one(self):
        self.assertEqual({'vit': 250, 'agi': -20, 'ap': -2, 'range': 0}, self.run_page("""
            $('fm-sim-start').click();
            throwRune('agi', 2, 'sc');
            throwRune('range', 0, 'sc');
            return sent('fm-sim-inv');"""))

    def test_an_owned_piece_opens_with_its_raised_malus_and_keeps_it(self):
        self.assertEqual([['-10', '-10'], ['0', '0'], {'vit': 240, 'agi': -10, 'ap': -2, 'range': 0}], self.run_page("""
            return [[field(1, 0).value, field(1, 1).value], [field(3, 0).value, field(3, 1).value], sent('fm-inv')];
            """, rolls={'vit': 240, 'agi': -10, 'ap': -2, 'range': 0}))

    def test_an_owned_piece_past_zero_keeps_its_roll_until_the_player_changes_it(self):
        self.assertEqual(4, self.run_page("return sent('fm-inv').agi;", rolls={'agi': 4}))

    def test_a_cancelled_malus_reaches_the_inventory_the_page_and_the_builds(self):
        structure = get_structure('dofus3')
        reach = structure.get_stat_by_key('range')
        item = next(item for item in structure.get_items_list()
                    if structure.get_type_name_by_id(item.type) in MAGEABLE_TYPES
                    and dict(item.stats).get(reach.id) == -1)
        stats = self.run_page("""
            $('fm-sim-start').click();
            throwRune('range', 0, 'sc');
            return sent('fm-sim-inv');""", item=_item_payload(structure, item, 'en'))
        self.assertEqual(0, stats['range'])
        folder = InventoryFolder.objects.create(user=self.user, name='Bag', game_version='dofus3')
        answer = self.client.post('/inventory/add/', {
            'item_id': item.id, 'folder_id': folder.id, 'stats': json.dumps(stats)})
        self.assertEqual({'ok': True, 'folder_id': folder.id, 'count': 1}, answer.json())
        row = InventoryItem.objects.get()
        self.assertEqual(0, json.loads(row.custom_stats)['range'])
        self.assertEqual(0, get_inventory_stat_overrides(folder)[item.id][reach.id])
        page = self.client.get('/forgemagie/?inv=%d' % row.id).content.decode('utf-8')
        config = json.loads(page.split('id="fm-config"')[1].split('>', 1)[1].split('</script>')[0])
        self.assertEqual(0, config['preload']['stats']['range'])
