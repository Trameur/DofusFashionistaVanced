# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The usage share of an item never exceeds the whole, and a mount never counts as the equipment that has its id."""
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from chardata.management.commands import reindex_builds_by_item as reindex
from chardata.models import Char, ItemInSharedBuild, ItemPopularity
from chardata.official_site import get_item_link
from fashionistapulp.structure import get_structure


def _shared_id():
    structure = get_structure('touch')
    for mount in structure.get_concatenated_items_lists():
        if mount.ankama_type != 'mounts':
            continue
        owner = structure.get_item_by_ankama_id(mount.ankama_id)
        if owner.ankama_type != 'mounts':
            return mount, owner
    raise AssertionError('no mount shares its id with an equipment')


class ItemUsageTests(TestCase):

    def rebuild(self, worn, levels, version):
        chars = [Char.objects.create(level=level, link_shared=True, game_version=version,
                                     minimal_solution=b'set') for level in levels]
        with patch.object(reindex, 'get_solution', return_value=SimpleNamespace(item_list=worn)):
            call_command('reindex_builds_by_item', stdout=StringIO())
        return chars

    def test_wearers_under_the_item_level_are_listed_but_not_counted(self):
        structure = get_structure('dofus3')
        hat = next(item for item in structure.types[200]['Hat']
                   if not item.removed and item.level == 200)
        self.rebuild([hat], [50, 60, 200], 'dofus3')
        usage = ItemPopularity.objects.get(ankama_id=hat.ankama_id)
        self.assertEqual((1, 1), (usage.builds, usage.eligible))
        self.assertEqual(3, ItemInSharedBuild.objects.filter(ankama_id=hat.ankama_id).count())

    def test_a_mount_is_not_counted_as_the_equipment_with_its_id(self):
        mount, _owner = _shared_id()
        self.rebuild([mount], [200], 'touch')
        self.assertFalse(ItemPopularity.objects.exists())
        self.assertFalse(ItemInSharedBuild.objects.exists())

    def test_the_equipment_is_counted_beside_the_mount(self):
        mount, owner = _shared_id()
        for worn in ([mount, owner], [owner, mount]):
            with self.subTest(worn=[item.name for item in worn]):
                Char.objects.all().delete()
                self.rebuild(worn, [200], 'touch')
                usage = ItemPopularity.objects.get()
                self.assertEqual((owner.ankama_id, 1, 1),
                                 (usage.ankama_id, usage.builds, usage.eligible))

    def test_the_page_of_the_mount_shows_no_usage_of_the_equipment_and_offers_no_set_around_it(self):
        mount, owner = _shared_id()
        ItemPopularity.objects.create(ankama_id=owner.ankama_id, game_version='touch',
                                      builds=3, eligible=4)
        char = Char.objects.create(name='Paper Set', char_class='Iop', level=200, link_shared=True,
                                   game_version='touch', minimal_solution=b'set')
        ItemInSharedBuild.objects.create(ankama_id=owner.ankama_id, game_version='touch', char=char)
        seen = {}
        for item in (mount, owner):
            response = self.client.get(
                get_item_link(item.ankama_type, item.ankama_id, item.name, 'touch'), follow=True)
            self.assertEqual(200, response.status_code)
            seen[item.ankama_type] = (response.context['item_popularity'] is not None,
                                      len(response.context['builds_using']),
                                      '/touch/setup/?item=%d' % item.ankama_id in response.content.decode())
        self.assertEqual({'mounts': (False, 0, False), owner.ankama_type: (True, 1, True)}, seen)
