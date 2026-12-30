# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A pasted or read text finds its piece in the language it is written in, whatever the language of the page, with curly apostrophes and with a number in the name."""
from unittest import skipIf

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_script_for_tests import run_on_page
from chardata.models import InventoryFolder
from chardata.node_for_tests import NODE
from fashionistapulp.structure import get_structure


class TheItemSearchReadsAnotherLanguageTests(TestCase):

    def setUp(self):
        structure = get_structure('dofus3')
        self.piece = next(
            item for item in structure.get_unique_items_by_type_and_level('Hat', 200)
            if structure.get_item_name_in_language(item, 'fr').startswith('Coiffe')
            and 'Coiffe' not in item.name)
        self.french = structure.get_item_name_in_language(self.piece, 'fr')

    def found(self, **query):
        return {item['id']: item['name'] for item in self.client.get(
            '/forgemagie/items/', dict(query, q=self.french, all_types=1)).json()['items']}

    def test_a_french_name_finds_its_piece_on_an_english_page_under_its_english_name(self):
        self.assertEqual(self.piece.name, self.found(lang='fr').get(self.piece.id))

    def test_an_unknown_language_reads_like_the_page(self):
        self.assertEqual(self.found(), self.found(lang='xx'))


@skipIf(NODE is None, 'node is not installed')
class TheNameLineOfATextTests(TestCase):

    def setUp(self):
        user = User.objects.create_user('textreader', 'textreader@example.test', 'pw')
        folder = InventoryFolder.objects.create(user=user, name='Bank')
        self.client.force_login(user)
        self.page = self.client.get('/inventory/?folder=%d' % folder.id).content.decode('utf-8')

    def asked(self, text):
        from urllib.parse import parse_qs, urlsplit
        url = run_on_page(self.page, """
            answers.push({items: [{id: 1, name: 'Mist Hat', level: 1, stats: []}]});
            document.getElementById('inv-text-input').value = %r;
            document.getElementById('inv-text-read').click();
            await settled();
            return sent.length ? sent[0][0] : '';
        """ % text)
        query = parse_qs(urlsplit(url).query)
        return query.get('q', [''])[0], query.get('lang', [''])[0]

    def test_the_search_is_asked_in_the_language_the_stats_are_in(self):
        self.assertEqual(('Coiffe de Brume', 'fr'),
                         self.asked('Coiffe de Brume\n201 Vitalité\n15 Sagesse\n12 Dommages Neutre'))

    def test_a_curly_apostrophe_is_an_apostrophe(self):
        self.assertEqual("Mist's Hat", self.asked('Mist\u2019s Hat\n201 Vitality')[0])

    def test_a_first_line_with_a_number_that_is_not_a_stat_is_a_name(self):
        self.assertEqual('1001 Mists Torque', self.asked('1001 Mists Torque\n201 Vitality')[0])
        self.assertEqual('Mist Belt 2', self.asked('Mist Belt 2\n201 Vitality')[0])

    def test_a_stat_or_a_later_line_with_a_number_is_not_a_name(self):
        self.assertEqual('Mist Hat', self.asked('201 Vitality\nLevel 200\nMist Hat')[0])
