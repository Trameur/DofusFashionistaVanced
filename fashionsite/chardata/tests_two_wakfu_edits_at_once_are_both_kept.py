# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Two edits of one Wakfu build at the same moment are both kept, and a full Wakfu inventory says so."""
from unittest.mock import patch

from chardata.inventory_view import MAX_FOLDERS_PER_VERSION
from chardata.models import Char, InventoryFolder
from chardata.wakfu_solution_for_tests import ResultPageCase


class AWakfuBuildIsLockedTheSameWayTests(ResultPageCase):

    def test_two_pieces_forbidden_at_once_are_both_kept(self):
        first, second = [item for item in self.stored.item_per_slot.values() if item][:2]
        real, pending = Char.objects.select_for_update, [second]

        def forbid(item_id):
            self.client.post(self.path('setitemforbidden'), {'item_id': item_id, 'forbidden': 'true'})

        def wait(*args, **kwargs):
            if pending:
                forbid(pending.pop())
            return real(*args, **kwargs)
        with patch.object(Char.objects, 'select_for_update', side_effect=wait):
            forbid(first)
        self.assertEqual({first, second}, set(self.choices().forbidden))


class AFullWakfuInventorySaysSoTests(ResultPageCase):

    def test_the_limit_stands_in_place_of_the_form(self):
        InventoryFolder.objects.bulk_create(
            InventoryFolder(user=self.owner, name='Stock %d' % number, game_version='wakfu')
            for number in range(MAX_FOLDERS_PER_VERSION))
        page = self.client.get('/fr/wakfu/inventory/')
        self.assertNotContains(page, 'class="inv-folder-form"')
        self.assertContains(page, 'Limite de %d dossiers atteinte.' % MAX_FOLDERS_PER_VERSION)
