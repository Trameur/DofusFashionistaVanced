# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The element guide shows the turns stored for its own version, and the class galleries under them."""
import re
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import default_elements, guide_tables, guides_content
from chardata.tests_a_class_gets_its_own_gallery import _builds
from fashionistapulp.game_versions import reader_dofus_versions

GUIDE = 'which-element-for-my-class'
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
MIXED_GAPS = {'classes': {
    'Cra': {str(level): {'element': 'str', 'turns': {'str': 100.0, 'int': 60.0, 'cha': 90.0, 'agi': 1.0}}
            for level in guide_tables.SHOWN_LEVELS},
    'Iop': {'50': {'element': 'str', 'turns': {'str': 0, 'int': 0, 'cha': 0, 'agi': 0}},
            '100': {'element': 'str', 'turns': {'str': 9.0, 'int': 10.0, 'cha': 1.0, 'agi': 1.0}},
            '150': {'element': 'str', 'turns': {'str': 10.0, 'int': 9.0, 'cha': 1.0, 'agi': 1.0}},
            '200': {'element': 'str', 'turns': {'str': 10.0, 'int': 5.0, 'cha': 1.0, 'agi': 1.0}}}}}


def _rows(body):
    return [re.sub(r'<[^>]+>', ' ', row).split() for row in re.findall(r'<tr>(.*?)</tr>', body)][1:]


class TheElementFiguresTests(SimpleTestCase):

    def test_the_table_ranks_the_stored_turns(self):
        with mock.patch.dict(default_elements._CACHE, {'stagedbeta': MIXED_GAPS}):
            figures = guide_tables.element_figures('stagedbeta', 'fr')
        self.assertEqual(['Crâ'] + ['Terre', 'Eau', '10', '%'] * 4, _rows(figures['table'])[0])
        self.assertEqual('Iop aucun dégât Feu Terre 10 % Terre Feu 10 % Terre Feu 50 %'.split(),
                         _rows(figures['table'])[1])
        self.assertEqual(('2', '1', '1'),
                         (figures['classes'], figures['close'], figures['changes']))

    def test_a_new_table_replaces_the_figures(self):
        with mock.patch.dict(default_elements._CACHE, {'stagedbeta': MIXED_GAPS}):
            guide_tables.element_figures('stagedbeta', 'en')
        with mock.patch.dict(default_elements._CACHE,
                             {'stagedbeta': {'classes': {'Iop': MIXED_GAPS['classes']['Iop']}}}):
            self.assertEqual('1', guide_tables.element_figures('stagedbeta', 'en')['classes'])

    def test_every_version_shows_its_own_classes_and_no_token(self):
        for version in reader_dofus_versions():
            classes = default_elements.default_elements_table(version)['classes']
            for language in LANGUAGES:
                guide = guides_content.get_guide(GUIDE, language, version)
                self.assertEqual(len(classes), len(_rows(guide['body'])), (version, language))
                for field in ('title', 'desc', 'lead', 'body'):
                    self.assertNotIn('[[', guide[field], (version, language, field))

    def test_the_element_matters_more_on_retro_than_on_dofus3(self):
        def share(version):
            figures = guide_tables.element_figures(version, 'en')
            return int(figures['close']) / int(figures['classes'])
        self.assertLess(share('retro'), share('dofus3'))


class TheElementGuidePageTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _html(self, path):
        response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def test_the_page_links_the_class_galleries_of_its_version(self):
        _builds(10)
        _builds(10, char_class='Iop', game_version='retro')
        slug = guides_content.slug_for(GUIDE, 'en')
        for prefix, expected in (('', '/sharedbuilds/cra/'), ('/retro', '/retro/sharedbuilds/iop/')):
            html = self._html('%s/guides/%s/' % (prefix, slug))
            self.assertEqual([expected], re.findall(r'href="([^"]*/sharedbuilds/[a-z]+/)"', html))

    def test_the_hub_lists_it_in_every_language(self):
        for language in LANGUAGES:
            html = self._html('/guides/' if language == 'en' else '/%s/guides/' % language)
            self.assertIn('/guides/%s/' % guides_content.slug_for(GUIDE, language), html)
