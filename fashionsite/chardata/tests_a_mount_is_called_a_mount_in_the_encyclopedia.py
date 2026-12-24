# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The encyclopedia names a mount and a pet by what they are, though both sit in the same slot."""
import re

from django.test import Client, TestCase

from chardata.official_site import get_item_link
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = {'dofus3': '', 'dofus2': '/dofus2', 'touch': '/touch'}


class AMountIsCalledAMountInTheEncyclopediaTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def piece(self, version, ankama_type):
        return next(item for item in get_structure(version).get_unique_items_by_type_and_level('Pet', 200)
                    if not item.removed and item.ankama_type == ankama_type)

    def title(self, version, item):
        answer = Client().get(get_item_link(item.ankama_type, item.ankama_id, item.localized_names['fr'],
                                            game_version=version), HTTP_ACCEPT_LANGUAGE='fr', follow=True)
        self.assertEqual(200, answer.status_code)
        return re.search(r'<title>(.*?)</title>', answer.content.decode('utf-8'), re.S).group(1)

    def test_the_title_of_the_page_says_which_one_it_is(self):
        for version in VERSIONS:
            for ankama_type, word in (('mounts', 'Monture'), ('equipment', 'Familier')):
                with self.subTest(version=version, word=word):
                    self.assertIn('%s, niveau' % word, self.title(version, self.piece(version, ankama_type)))

    def test_the_cards_of_a_search_say_so_too(self):
        for version, prefix in VERSIONS.items():
            with self.subTest(version=version):
                mount = self.piece(version, 'mounts')
                answer = Client().get('/fr%s/encyclopedia/' % prefix, {'q': mount.localized_names['fr'], 'type': 'Pet'})
                cards = answer.context['items_page'].object_list
                self.assertEqual({'Monture'}, {card['type_name'] for card in cards
                                               if card['ankama_type'] == 'mounts'})
