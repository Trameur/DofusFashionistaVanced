# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A language typed before an item or set address leads to its page on every version."""
from django.test import Client, TestCase

from fashionistapulp.game_versions import GAME_VERSIONS, prefixed_reader_versions
from fashionistapulp.structure import get_structure, set_current_game_version


class ALanguageTypedBeforeAnItemAddressLeadsToItTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def pages(self, version):
        structure = get_structure(version)
        hat = next(item for item in structure.get_unique_items_by_type_and_level('Hat', 200)
                   if not item.removed and item.ankama_id and item.ankama_type)
        set_id = next(set_id for set_id, worn in structure.sets_dict.items()
                      if not structure.is_hidden_set(worn))
        return ['/encyclopedia/item/%s/%d-x/' % (hat.ankama_type, hat.ankama_id),
                '/encyclopedia/set/%d/' % set_id]

    def test_an_item_and_a_set_move_to_their_own_address(self):
        prefixes = [('dofus3', '')] + [(key, '/' + GAME_VERSIONS[key].prefix)
                                       for key in prefixed_reader_versions()]
        for version, prefix in prefixes:
            for path in self.pages(version):
                for language in ('fr', 'de', 'es', 'pt'):
                    with self.subTest(version=version, path=path, language=language):
                        first = Client().get('/' + language + prefix + path)
                        self.assertEqual(301, first.status_code)
                        own = first['Location']
                        self.assertTrue(own.startswith(prefix + '/encyclopedia/'), own)
                        again = Client().get('/' + language + own)
                        self.assertEqual((301, own), (again.status_code, again['Location']))
                        self.assertEqual(200, Client().get(own).status_code)
