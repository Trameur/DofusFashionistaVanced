import json
from html.parser import HTMLParser
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import TestCase

from chardata.guides_content import GUIDES
from chardata.models import Char, ItemPopularity
from chardata.solution_view import shared_build_path
from chardata.tests_the_touch_gallery_filters_on_temporix import _solution


class _Head(HTMLParser):

    def __init__(self, response):
        super().__init__()
        self.meta = {}
        self.structured_data = []
        self.script = None
        self.feed(response.content.decode('utf-8'))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta' and 'content' in attrs:
            self.meta[attrs.get('name') or attrs.get('property')] = attrs['content']
        if tag == 'script' and attrs.get('type') == 'application/ld+json':
            self.script = []

    def handle_data(self, text):
        if self.script is not None:
            self.script.append(text)

    def handle_endtag(self, tag):
        if tag == 'script' and self.script is not None:
            self.structured_data.append(json.loads(''.join(self.script)))
            self.script = None


class DofusMetadataTests(TestCase):

    def head(self, path):
        response = self.client.get(path, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, response.status_code)
        return _Head(response)

    def test_the_most_used_page_names_dofus_3_with_or_without_counts(self):
        path = '/encyclopedia/most-used/'
        item = SimpleNamespace(ankama_id=301, ankama_type='hat', level=40,
                               type=1, name='Paper Hat')
        structure = Mock()
        structure.get_item_by_ankama_id.return_value = item
        structure.get_type_name_by_id.return_value = 'Hat'
        structure.get_item_name_in_language.return_value = item.name
        structure.get_concatenated_items_lists.return_value = []
        with patch('chardata.encyclopedia_view.get_structure', return_value=structure):
            empty = self.head(path).meta['description']
            ItemPopularity.objects.create(ankama_id=item.ankama_id, builds=45, eligible=100)
            populated = self.head(path).meta['description']
        self.assertTrue(empty.startswith('Dofus 3. '))
        self.assertTrue(populated.startswith('Dofus 3. '))
        self.assertIn('100 builds', populated)

    def test_the_guide_article_names_dofus_3_in_both_fields(self):
        block = {'title': 'Paper & ink', 'desc': 'Craft a "paper" hat.',
                 'lead': '', 'body': '<p>Fold the paper.</p>'}
        guide = {'published': '2026-01-01', 'i18n': {'en': block}}
        with patch.dict(GUIDES, {'getting-started': guide}):
            head = self.head('/guides/getting-started/')
        article, = [entry for entry in head.structured_data if entry['@type'] == 'Article']
        self.assertEqual('Paper & ink - Dofus 3', article['headline'])
        self.assertEqual('Dofus 3. Craft a "paper" hat.', article['description'])

    def test_the_public_build_title_names_dofus_3(self):
        char = Char.objects.create(
            name='Paper Set', char_name='Paper Set', char_class='Cra',
            char_build='Str', level=64, minimal_solution=_solution(False), link_shared=True)
        title = self.head(shared_build_path(char)).meta['og:title']
        self.assertIn('Paper Set', title)
        self.assertTrue(title.endswith(' - Dofus 3'))
