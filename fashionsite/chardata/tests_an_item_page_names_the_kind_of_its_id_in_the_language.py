# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The number of an item is followed by its kind in the language of the page."""
import re

from django.test import Client, TestCase

from chardata.official_site import get_item_link
from fashionistapulp.structure import get_structure

KINDS = {
    'equipment': {'en': 'Equipment', 'fr': 'Équipement', 'de': 'Ausrüstung', 'es': 'Equipo', 'pt': 'Equipamento'},
    'mounts': {'en': 'Mounts', 'fr': 'Montures', 'de': 'Reittiere', 'es': 'Monturas', 'pt': 'Montarias'},
}


class ItemKindTests(TestCase):

    def test_the_kind_follows_the_language(self):
        structure = get_structure('dofus3')
        for kind, words in KINDS.items():
            item = next(item for item in structure.get_items_list()
                        if item.ankama_type == kind and item.ankama_id and not getattr(item, 'removed', False))
            for language, word in words.items():
                with self.subTest(kind=kind, language=language):
                    link = re.sub(r'^https?://[^/]+', '', get_item_link(
                        kind, item.ankama_id, structure.get_item_name_in_language(item, language),
                        game_version='dofus3'))
                    if language != 'en':
                        link = '/%s%s' % (language, re.sub(r'^/(fr|de|es|pt)/', '/', link))
                    page = Client().get(link, HTTP_ACCEPT_LANGUAGE=language, follow=True).content.decode('utf-8')
                    self.assertIn('ID: %s (%s)' % (item.ankama_id, word), page)
