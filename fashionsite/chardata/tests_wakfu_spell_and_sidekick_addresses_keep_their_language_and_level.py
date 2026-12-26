import json
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_builds, wakfu_catalogue_view, wakfu_sidekicks_view, wakfu_spells_view
from chardata import wakfu_sidekicks_data as sidekicks
from chardata import wakfu_spells_data as spells
from chardata.tests_a_page_in_five_languages_says_so import (
    _alternates_of, _canonical_of, _language_of)
from chardata.url_language import SITE_URL
from chardata.wakfu_flag_for_tests import wakfu_flag

LIST = '/wakfu/spells/'
CLASS = LIST + 'class/81-ember/'
FRENCH = '/fr' + LIST + 'class/81-braise/'
SIDEKICK = '/wakfu/encyclopedia/sidekick/65-spark/'


def names(language=None):
    return {81: 'Braise' if language == 'fr' else 'Ember'}


def index(language):
    return spells.Index(language, tuple(names(language).items()), {}, {}, {}, {})


class WakfuAddressesTests(TestCase):
    def setUp(self):
        cache.clear()
        switched = wakfu_flag(True)
        switched.__enter__()
        self.addCleanup(switched.__exit__, None, None, None)
        for patch in (mock.patch.object(spells, 'index', side_effect=index),
                      mock.patch.object(wakfu_builds, 'class_names', side_effect=names),
                      mock.patch.object(wakfu_spells_view.wakfu_deck, 'slots_open', return_value=(2, 1)),
                      mock.patch.object(wakfu_spells_view, '_sections', return_value=[])):
            patch.start()
            self.addCleanup(patch.stop)

    def test_only_the_flags_take_the_level_shown_on_each_page(self):
        one = sidekicks.Sidekick(65, 'Spark', '', 10, 120, False, None, 'spark')
        detail = sidekicks.Detail('', (), (), (), (), (), {}, {})
        labels = {'en': 'Spark', 'fr': 'Etincelle'}
        with mock.patch.object(sidekicks, 'sidekick', return_value=one), \
                mock.patch.object(sidekicks, 'detail', return_value=detail), \
                mock.patch.object(wakfu_catalogue_view, '_names', return_value=labels), \
                mock.patch.object(wakfu_sidekicks_view, 'state_targets', return_value=[]):
            for path, target, asked, shown in (
                    (CLASS, FRENCH, 100, 100), (CLASS, FRENCH, 0, 1),
                    (SIDEKICK, '/fr/wakfu/encyclopedia/sidekick/65-etincelle/', 100, 100),
                    (SIDEKICK, '/fr/wakfu/encyclopedia/sidekick/65-etincelle/', 999, 120)):
                with self.subTest(path=path, asked=asked):
                    response = self.client.get(path, {'level': asked, 'extra': 'drop'},
                                               HTTP_ACCEPT_LANGUAGE='en')
                    self.assertEqual(200, response.status_code)
                    html = response.content.decode()
                    self.assertEqual(SITE_URL + path, _canonical_of(html))
                    self.assertEqual(SITE_URL + target, _alternates_of(html)['fr'])
                    self.assertEqual(SITE_URL + target + '?level=%d' % shown,
                                     response.context['alternate_urls']['fr'])

    def test_the_header_can_change_the_words_without_moving_the_list_or_class(self):
        for prefix, path, language in (('', CLASS, 'fr'), ('/fr', FRENCH, 'en')):
            for url in (prefix + LIST, path):
                with self.subTest(url=url):
                    response = self.client.get(url, HTTP_ACCEPT_LANGUAGE=language)
                    self.assertEqual(200, response.status_code)
                    html = response.content.decode()
                    self.assertEqual('fr', _language_of(html))
                    self.assertEqual(SITE_URL + url, _canonical_of(html))
                    data = json.loads(response.context['breadcrumb_jsonld'])
                    crumbs = [one['item'] for one in data['itemListElement']]
                    self.assertEqual(SITE_URL + prefix + LIST, crumbs[1])
                    self.assertEqual(SITE_URL + url, crumbs[-1])

    def test_a_stale_slug_keeps_the_prefix_and_query(self):
        query = '?level=91&x=a%2Bb'
        for prefix, target, language in (('', CLASS, 'fr'), ('/fr', FRENCH, 'en')):
            with self.subTest(prefix=prefix):
                response = self.client.get(prefix + LIST + 'class/81-old/' + query,
                                           HTTP_ACCEPT_LANGUAGE=language)
                self.assertEqual(301, response.status_code)
                self.assertEqual(target + query, response['Location'])
