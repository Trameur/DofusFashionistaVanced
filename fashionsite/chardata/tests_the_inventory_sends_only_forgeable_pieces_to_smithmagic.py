# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The inventory sends to the smithmagic page the pieces a rune can change, and no other."""
from django.contrib.auth.models import User
from django.test import TestCase

from chardata.forgemagie_data import MAGEABLE_TYPES
from chardata.models import InventoryFolder, InventoryItem
from fashionistapulp.game_versions import GAME_VERSIONS
from fashionistapulp.structure import get_structure


class TheInventoryOffersSmithmagicTests(TestCase):

    def test_only_a_piece_that_takes_runes_has_the_link(self):
        owner = User.objects.create_user('smith', password='pw')
        self.client.force_login(owner)
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            structure = get_structure(version)
            first = {}
            for item in structure.get_items_list():
                first.setdefault(structure.get_type_name_by_id(item.type), item)
            self.assertLess(set(MAGEABLE_TYPES) & set(first), set(first))
            folder = InventoryFolder.objects.create(user=owner, name='All', game_version=version)
            game = GAME_VERSIONS[version]
            page_url = (game.prefix and '/' + game.prefix) + '/inventory/?folder=%d' % folder.id
            rows = {kind: InventoryItem.objects.create(folder=folder, item_id=item.id, custom_stats='{}')
                    for kind, item in first.items()}
            page = self.client.get(page_url).content.decode('utf-8')
            for kind, row in rows.items():
                with self.subTest(version=version, kind=kind):
                    self.assertIn('id="inv-item-%d"' % row.id, page)
                    self.assertEqual(kind in MAGEABLE_TYPES, '?inv=%d"' % row.id in page)
