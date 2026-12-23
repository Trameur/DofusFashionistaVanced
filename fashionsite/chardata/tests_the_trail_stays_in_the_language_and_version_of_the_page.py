# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
import re

from django.test import TestCase

from chardata import guides_content
from chardata.tests_a_class_gets_its_own_gallery import _builds
from chardata.guides_view import _guide_url

SITE = 'https://dofusfashionista.gg'
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


def _prefix(language):
    return '' if language == 'en' else '/' + language


class TheTrailStaysInTheLanguageAndVersionOfThePageTests(TestCase):

    def _trail(self, path, language='en'):
        response = self.client.get(path, HTTP_ACCEPT_LANGUAGE=language)
        self.assertEqual(200, response.status_code, path)
        for block in re.findall(r'<script type="?application/ld\+json"?>(.*?)</script>',
                                response.content.decode('utf-8'), re.S):
            data = json.loads(block)
            if data.get('@type') == 'BreadcrumbList':
                return [(step['name'], step.get('item')) for step in data['itemListElement']]
        self.fail('%s declares no trail' % path)

    def test_the_first_step_is_the_home_page_of_the_language(self):
        _builds(2)
        for language in LANGUAGES:
            for page in ('/encyclopedia/', '/encyclopedia/sets/', '/encyclopedia/monsters/',
                         '/sharedbuilds/', '/sharedbuilds/cra/', '/retro/encyclopedia/'):
                with self.subTest(language=language, page=page):
                    trail = self._trail(_prefix(language) + page, language)
                    self.assertEqual(SITE + _prefix(language) + '/', trail[0][1])

    def test_a_set_goes_through_the_list_of_sets_like_its_visible_trail(self):
        html = self.client.get('/retro/encyclopedia/sets/').content.decode('utf-8')
        path = re.search(r'/retro/encyclopedia/set/[^"\s>]+', html).group(0)
        trail = self._trail(path)
        self.assertEqual(
            [SITE + '/', SITE + '/retro/encyclopedia/', SITE + '/retro/encyclopedia/sets/',
             SITE + path],
            [url for _name, url in trail])
        self.assertEqual('All sets', trail[2][0])

    def test_a_guide_goes_through_the_hub_of_the_version_it_is_indexed_under(self):
        for version, hub_version in (('dofus3', ''), ('touch', '/touch'), ('beta', '')):
            for language in LANGUAGES:
                path = _guide_url(version, guides_content.slug_for('lock-and-dodge', language))
                with self.subTest(path=path):
                    trail = self._trail(path, language)
                    self.assertEqual(SITE + _prefix(language) + '/', trail[0][1])
                    self.assertEqual(SITE + _prefix(language) + hub_version + '/guides/',
                                     trail[1][1])
