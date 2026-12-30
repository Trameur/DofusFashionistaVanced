# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A line the piece lists and the player sets to 0 is saved as 0, and the search reads 0 instead of the encyclopedia value."""
import json
from unittest import skipIf

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_script_for_tests import run_on_page
from chardata.inventory_solver import get_inventory_stat_overrides
from chardata.models import InventoryFolder, InventoryItem
from chardata.node_for_tests import NODE
from fashionistapulp.structure import get_structure


@skipIf(NODE is None, 'node is not installed')
class ALineAtZeroTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('zeroroll', 'zeroroll@example.test', 'pw')
        self.folder = InventoryFolder.objects.create(user=self.user, name='Bank')
        self.structure = get_structure('dofus3')
        self.piece = next(item for item in self.structure.get_unique_items_by_type_and_level('Hat', 200)
                          if any(self.key(stat) == 'vit' for stat, _value in item.stats))
        self.row = InventoryItem.objects.create(folder=self.folder, item_id=self.piece.id)
        self.client.force_login(self.user)
        self.page = self.client.get('/inventory/?folder=%d' % self.folder.id).content.decode('utf-8')

    def key(self, stat_id):
        return self.structure.get_stat_by_id(stat_id).key

    def test_the_editor_saves_the_zero_and_not_an_added_line_left_at_zero(self):
        sent = run_on_page(self.page, """
            var one = piece(%d);
            one.edit.click();
            one.fields().forEach(function (field) { field.value = 0; });
            var more = one.card.querySelector('.inv-editor-actions select');
            more.value = 'ap';
            more.fire('change');
            one.save().click();
            await settled();
            return sent[0];
        """ % self.row.id, [self.row.id])
        self.assertEqual({self.key(stat): 0 for stat, value in self.piece.stats if value},
                         json.loads(sent[1]['stats']))
        self.client.post(sent[0], sent[1])
        vit = self.structure.get_stat_by_key('vit').id
        self.assertEqual(0, get_inventory_stat_overrides(self.folder)[self.piece.id][vit])

    def test_a_line_of_the_read_text_set_to_zero_is_sent(self):
        payload = {'id': self.piece.id, 'name': 'Mist Hat', 'level': 200,
                   'stats': [{'key': 'vit', 'min': 200, 'value': 250}]}
        sent = run_on_page(self.page, """
            answers.push({items: [%s]});
            document.getElementById('inv-text-input').value = 'Mist Hat\\n201 Vitality\\n3 Wisdom';
            document.getElementById('inv-text-read').click();
            await settled();
            document.querySelectorAll('.inv-editor-row input').forEach(function (field) { field.value = 0; });
            document.getElementById('inv-ocr-add').click();
            await settled();
            return sent[1][1];
        """ % json.dumps(payload))
        self.assertEqual({'vit': 0}, json.loads(sent['stats']))
