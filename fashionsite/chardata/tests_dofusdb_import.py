# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A public DofusDB build reads back from its link, and nothing about its owner stays."""

import json
import logging
import sys
import urllib.error
import urllib.parse
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils.translation import gettext, override

from chardata import (build_link_import, build_sites, dofusbook_import,
                      dofusdb_import, text_build_view)
from chardata.dofusbook_import import ImportError_, MAX_BODY
from chardata.models import Char, CharBaseStats, ImportAttempt
from chardata.options import get_options
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import (
    BROWSER, _hidden)

BUILD_ID = '0123456789abcdef01234567'
LINK = 'https://dofusdb.fr/es/tools/stuff/' + BUILD_ID
SECRETS = ('hidden-owner@test.local', 'not-a-real-hash', 'OwnerNickname')


def _item(ankama_id, name='Invented piece'):
    return {'id': ankama_id, 'typeId': 1, 'level': 1,
            'name': {'id': '1', 'en': name, 'fr': name + ' FR'}}


def _answer(**changes):
    """An invented build in the shape their API gives."""
    answer = {
        '_id': BUILD_ID, 'shared': 'public', 'name': ' Invented archer ', 'level': 200,
        'breed': {'id': 9, 'className': 'BreedData'},
        'items': {'rings': [_item(2469), _item(22186)],
                  'dofus': [_item(694), _item(7754), _item(739)],
                  'amulet': _item(17103), 'pet': _item(33000)},
        'exo': [{'_id': 'a1', 'stat': 1, 'value': 1}, {'_id': 'a2', 'stat': 23, 'value': 1}],
        'base': {'vitality': 0, 'strength': 0, 'intelligence': 0, 'agility': 398,
                 'chance': 0, 'wisdom': 0},
        'parchment': {'vitality': 100, 'strength': 0, 'intelligence': 0, 'agility': 100,
                      'chance': 0, 'wisdom': 0},
        'preview': 'https://api.dofusdb.fr/img/stuffs/x.jpg',
        'user': {'email': SECRETS[0], 'password': SECRETS[1], 'nickname': SECRETS[2]},
        'later_field': SECRETS[2],
    }
    answer.update(changes)
    return answer


class _Opener(object):
    """Answers every request with one body, or raises, and keeps what was asked."""

    def __init__(self, body=None, error=None):
        self.body = (body if isinstance(body, bytes) else
                     json.dumps(_answer() if body is None else body).encode('utf-8'))
        self.error = error
        self.asked = []

    def __call__(self, request, timeout=None, hosts=None):
        self.asked.append((request, timeout, hosts))
        if self.error is not None:
            raise self.error
        return self

    def read(self, size=-1):
        return self.body[:size]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_error(code):
    return urllib.error.HTTPError(LINK, code, 'no', {}, None)


class _FreshCache(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)


class TheLinkIsRecognisedTests(SimpleTestCase):

    def test_the_build_page_reads_with_and_without_its_language(self):
        for url in (LINK, LINK + '/', LINK + '?ref=1#top',
                    'https://DofusDB.fr/es/tools/stuff/' + BUILD_ID.upper(),
                    'https://www.dofusdb.fr/tools/stuff/' + BUILD_ID,
                    'dofusdb.fr/fr/tools/stuff/' + BUILD_ID):
            with self.subTest(url=url):
                self.assertEqual(BUILD_ID, dofusdb_import.parse_link(url))

    def test_other_pages_and_hosts_are_not_builds(self):
        for url in ('https://dofusdb.fr/fr/database/object/694', 'https://dofusdb.fr/',
                    'https://dofusdb.fr.example.com/fr/tools/stuff/' + BUILD_ID,
                    'https://example.com/fr/tools/stuff/' + BUILD_ID,
                    'https://api.dofusdb.fr/fr/tools/stuff/' + BUILD_ID):
            with self.subTest(url=url):
                self.assertFalse(dofusdb_import.is_build_page(url))
                self.assertIsNone(dofusdb_import.parse_link(url))

    def test_an_id_that_is_not_24_hex_characters_asks_nothing(self):
        for tail in ('', '/', '/' + BUILD_ID[:-1], '/' + BUILD_ID + '0',
                     '/' + BUILD_ID[:-1] + 'g', '/..%2Fusers', '/' + BUILD_ID + '%0A'):
            opener = _Opener()
            with self.subTest(tail=tail), self.assertRaises(ImportError_) as caught:
                dofusdb_import.read_build('https://dofusdb.fr/fr/tools/stuff' + tail,
                                          opener=opener)
            self.assertEqual('bad_link', caught.exception.reason)
            self.assertEqual([], opener.asked)
        with self.assertRaises(ImportError_):
            dofusdb_import.fetch_build('../users', opener=_Opener())


class TheRequestTests(_FreshCache):

    def test_it_names_the_fields_it_wants_and_the_owner_is_not_one(self):
        opener = _Opener()
        dofusdb_import.read_build(LINK, opener=opener)
        request = opener.asked[0][0]
        url = urllib.parse.urlsplit(request.full_url)
        self.assertEqual(('https', 'api.dofusdb.fr', '/stuffs/' + BUILD_ID),
                         (url.scheme, url.netloc, url.path))
        asked = urllib.parse.parse_qsl(url.query)
        self.assertEqual({'$select[]'}, {key for key, _value in asked})
        self.assertEqual({'name', 'level', 'breed', 'items', 'base', 'parchment',
                          'exo', 'shared'}, {value for _key, value in asked})

    def test_it_says_who_asks_and_nothing_about_the_reader(self):
        opener = _Opener()
        dofusdb_import.read_build(LINK, opener=opener)
        request = opener.asked[0][0]
        headers = {name.lower(): value for name, value in request.header_items()}
        self.assertEqual({'user-agent', 'accept'}, set(headers))
        self.assertIn('DofusFashionista', headers['user-agent'])
        self.assertNotIn('Mozilla', headers['user-agent'])
        self.assertEqual('GET', request.get_method())
        self.assertIsNone(request.data)

    def test_only_their_api_host_may_answer_and_in_a_set_time(self):
        opener = _Opener()
        with mock.patch('chardata.dofusbook_import._urlopen_allowlisted', opener):
            dofusdb_import.read_build(LINK)
        _request, timeout, hosts = opener.asked[0]
        self.assertEqual({'api.dofusdb.fr'}, set(hosts))
        self.assertEqual(dofusbook_import.TIMEOUT, timeout)

    def test_a_beta_link_is_asked_of_the_beta_and_read_as_the_beta(self):
        beta = LINK.replace('//dofusdb', '//beta.dofusdb')
        self.assertEqual('beta', self._version_and_host(beta, 'api.beta.dofusdb.fr'))
        # The two sides give one id to two builds: the first answer is not the second's
        self.assertEqual('dofus3', self._version_and_host(LINK, 'api.dofusdb.fr'))

    def _version_and_host(self, link, host):
        opener = _Opener()
        with mock.patch('chardata.dofusbook_import._urlopen_allowlisted', opener):
            read = dofusdb_import.read_build(link)
        request, _timeout, hosts = opener.asked[0]
        self.assertEqual((host, {host}), (request.host, set(hosts)))
        return read['game_version']

    def test_a_second_read_within_minutes_asks_nothing(self):
        opener = _Opener()
        first = dofusdb_import.read_build(LINK, opener=opener)
        self.assertEqual(first, dofusdb_import.read_build(LINK, opener=opener))
        self.assertEqual(1, len(opener.asked))
        self.assertLessEqual(dofusdb_import.CACHE_SECONDS, 600)

    def test_each_failure_has_its_reason(self):
        for opener, reason in (
                (_Opener(error=_http_error(404)), 'not_shared'),
                (_Opener(error=_http_error(401)), 'private_build'),
                (_Opener(error=_http_error(403)), 'refused'),
                (_Opener(error=_http_error(429)), 'refused'),
                (_Opener(error=_http_error(502)), 'unreachable'),
                (_Opener(error=OSError('down')), 'unreachable'),
                (_Opener(b' ' * (MAX_BODY + 10)), 'unreadable'),
                (_Opener(b'<html>'), 'unreadable'), (_Opener([]), 'unreadable'),
                (_Opener({'name': 'x'}), 'unreadable'),
                (_Opener(_answer(shared='private')), 'private_build'),
                (_Opener(_answer(items={'rings': [], 'dofus': []})), 'empty'),
                (_Opener(_answer(items={'belt': _item(999999999)})), 'wrong_version')):
            cache.clear()
            with self.subTest(reason=reason), self.assertRaises(ImportError_) as caught:
                dofusdb_import.read_build(LINK, opener=opener)
            self.assertEqual(reason, caught.exception.reason)


class TheBuildIsReadTests(_FreshCache):

    def _read(self, **changes):
        cache.clear()
        return dofusdb_import.read_build(LINK, opener=_Opener(_answer(**changes)))

    def test_everything_the_build_holds_comes_back(self):
        from fashionistapulp.structure import get_structure
        read = self._read()
        structure = get_structure('dofus3')
        self.assertEqual(('dofus3', 'dofusdb.fr', BUILD_ID, 'Invented archer', 200),
                         (read['game_version'], read['source_host'], read['build_id'],
                          read['name'], read['level']))
        self.assertEqual([], read['missing'])
        self.assertEqual({2469, 22186, 694, 7754, 739, 17103, 33000},
                         {structure.get_item_by_id(item_id).ankama_id
                          for item_id in read['item_ids']})
        self.assertEqual('Cra', read['char_class'])
        self.assertFalse(read['class_is_unknown'])
        self.assertEqual({'Agility': 398}, read['base_points'])
        self.assertEqual({'Vitality': 100, 'Agility': 100}, read['base_scrolled'])
        self.assertTrue(read['base_stats_complete'])
        self.assertEqual({'ap_exo': True, 'mp_exo': True, 'range_exo': False},
                         read['exo_options'])
        self.assertEqual({}, read['fm_global'])

    def test_an_exo_line_no_option_holds_is_said(self):
        read = self._read(exo=[{'stat': 19, 'value': 1}, {'stat': 1, 'value': 2},
                               {'stat': 11, 'value': 40}, {'stat': 11, 'value': 10},
                               {'stat': 4321, 'value': 3}, {'stat': 'x', 'value': 1}, 7])
        self.assertEqual({'ap_exo': True, 'mp_exo': False, 'range_exo': True},
                         read['exo_options'])
        self.assertEqual({'pa': 1, 'vi': 50, '#4321': 3}, read['fm_global'])

    def test_a_piece_we_do_not_know_is_named(self):
        items = {'belt': _item(999999999, 'Invented belt'), 'amulet': _item(17103)}
        with override('fr'):
            read = self._read(items=items)
        self.assertEqual(['Invented belt FR'], read['missing'])
        self.assertEqual([999999999], read['missing_ankama_ids'])
        self.assertEqual(1, len(read['item_ids']))

    def test_a_field_of_another_shape_is_left_out_not_guessed(self):
        read = self._read(breed='Cra', level='200', name=None, base=[], parchment=None,
                          exo={}, items={'amulet': _item(17103), 'belt': 'x', 'cape': None,
                                             'rings': [2469]})
        self.assertEqual(2, len(read['item_ids']))
        self.assertTrue(read['class_is_unknown'])
        self.assertIsNone(read['level'])
        self.assertEqual('', read['name'])
        self.assertEqual(({}, {}), (read['base_points'], read['base_scrolled']))
        self.assertFalse(read['base_stats_complete'])

    def test_every_characteristic_id_is_the_stat_its_code_stands_for(self):
        for stat, key in ((1, 'ap'), (23, 'mp'), (19, 'range'), (10, 'str'), (11, 'vit'),
                          (12, 'wis'), (13, 'cha'), (14, 'agi'), (15, 'int'), (18, 'ch'),
                          (25, 'pow'), (86, 'cridam'), (123, 'perspedam'),
                          (120, 'perrandam'), (125, 'permedam'), (92, 'neutdam')):
            with self.subTest(stat=stat):
                self.assertEqual(key, dofusbook_import.FM_CODES[dofusdb_import.EXO_CODES[stat]])
        self.assertLessEqual(set(dofusdb_import.EXO_CODES.values()),
                             set(dofusbook_import.FM_CODES))


@override_settings(BUILD_SITES_ENABLED=('dofusdb',))
class ThePasteTests(_FreshCache):

    def _post(self, opener, **fields):
        with mock.patch('chardata.dofusbook_import._urlopen_allowlisted', opener):
            return self.client.post('/import/text/', dict({'text': LINK}, **fields),
                                    HTTP_USER_AGENT=BROWSER, HTTP_ACCEPT_LANGUAGE='en')

    def test_the_owner_reaches_no_page_no_cache_no_record_and_no_log(self):
        kept = []
        with mock.patch.object(cache, 'set', side_effect=lambda *args, **kwargs:
                               kept.append(repr(args))), \
                self.assertLogs(level='DEBUG') as logs:
            logging.getLogger('chardata').debug('at least one line')
            page = self._post(_Opener())
        self.assertContains(page, 'Invented archer')
        self.assertTrue(any('dofusdb-build' in entry for entry in kept))
        records = repr(list(ImportAttempt.objects.values()))
        self.assertIn(BUILD_ID, records)
        for secret in SECRETS:
            for place in (page.content.decode('utf-8'), ''.join(kept), records,
                          '\n'.join(logs.output)):
                self.assertNotIn(secret, place)

    def test_an_answer_we_cannot_read_is_not_quoted(self):
        for body in (json.dumps({'user': _answer()['user']}).encode('utf-8'),
                     b'{"user": "OwnerNickname'):
            page = self._post(_Opener(body))
            self.assertContains(page, 'answered something we could not read')
            for secret in SECRETS:
                self.assertNotContains(page, secret)
                self.assertNotIn(secret, repr(list(ImportAttempt.objects.values())))

    def test_the_confirmed_build_holds_it_all(self):
        opener = _Opener()
        token = _hidden(self._post(opener), 'count_token')[0]
        self._post(opener, confirm='1', char_class='Cra', level='200', count_token=token)
        self.assertEqual(1, len(opener.asked))
        char = Char.objects.get()
        self.assertEqual(('Cra', 200, 'dofus3', 'Invented archer'),
                         (char.char_class, char.level, char.game_version, char.name))
        stats = {row.stat: (row.total_value, row.scrolled_value)
                 for row in CharBaseStats.objects.filter(char=char)}
        self.assertEqual((498, 100), stats['Agility'])
        self.assertEqual((100, 100), stats['Vitality'])
        self.assertEqual((0, 0), stats['Wisdom'])
        options = get_options(char)
        self.assertEqual((True, True, False), (options['ap_exo'], options['mp_exo'],
                                               options['range_exo']))

    def test_a_build_that_is_gone_or_hidden_has_its_own_sentence(self):
        page = self._post(_Opener(error=_http_error(404)))
        self.assertContains(page, 'it is private or was deleted')
        sentence = text_build_view._raisons_du_lien()['not_shared']
        for language in ('fr', 'es', 'pt', 'de'):
            with override(language):
                self.assertNotEqual(sentence, gettext(sentence))


class TheSiteWaitsForItsSwitchTests(_FreshCache):

    def test_production_does_not_name_it_yet(self):
        self.assertNotIn(build_sites.DOFUSDB,
                         sys.modules['fashionsite.settings'].BUILD_SITES_AGREED)

    @override_settings(BUILD_SITES_ENABLED=('dofusbook', 'dofus-stuffer', 'dofuscreator'))
    def test_without_the_switch_nothing_is_fetched_and_no_page_names_it(self):
        with mock.patch('chardata.dofusbook_import._urlopen_allowlisted',
                        side_effect=AssertionError('fetched')):
            page = self.client.post('/import/text/', {'text': LINK},
                                    HTTP_ACCEPT_LANGUAGE='en')
        self.assertContains(page, 'We cannot read links from that site yet.')
        self.assertNotIn('dofusdb.fr', build_link_import.readable_sites())
        for path in ('/privacy/', '/import/text/'):
            self.assertNotContains(self.client.get(path), 'DofusDB')

    @override_settings(BUILD_SITES_ENABLED=('dofusdb',))
    def test_with_the_switch_both_pages_name_it(self):
        self.assertEqual(['dofusdb.fr'], build_link_import.readable_sites())
        for path in ('/privacy/', '/import/text/'):
            self.assertContains(self.client.get(path), 'DofusDB')
