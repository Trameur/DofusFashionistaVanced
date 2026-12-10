# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A d-bk.net short link imports from the DofusBook host its one redirect names; a link wrapped in another site's link is read from inside."""

import json
import urllib.error
from unittest import mock

from django.test import SimpleTestCase, override_settings

from chardata import build_link_import, dofusbook_import, text_build_view
from chardata.dofusbook_import import ImportError_
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import (
    ALL_SITES, _ImportPage, _hidden, _rows)

SHORT = 'https://d-bk.net/fr/d/zZ9q1'

WRAPPED = ('https://social.example/i/flow/login?redirect_after_login='
           '%2Fintent%2Fpost%3Ftext%3Dmy%2Bbuild%26url%3Dhttps%253A%252F%252F'
           'd-bk.net%252Ffr%252Fd%252FzZ9q1%26hashtags%3Dfoo')


def _payload(game_version):
    from fashionistapulp.structure import get_structure
    structure = get_structure(game_version)
    items = [item for item in structure.items_dict.values() if item.ankama_id][:3]
    return {'stuff': {'name': 'Short build', 'character_level': 200},
            'items': [{'official': item.ankama_id, 'name': item.name} for item in items]}


class _Answer(object):

    def __init__(self, body=b'', status=200, headers=None):
        self.body, self.status, self.headers = body, status, headers or {}

    def read(self, *args):
        return self.body

    def getcode(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _opener(location, payload=None, seen=None, as_error=True):
    def open_(request, timeout=None):
        if seen is not None:
            seen.append(request.full_url)
        if request.full_url.startswith('https://d-bk.net/'):
            if location is None:
                return _Answer(b'<html></html>')
            if as_error:
                raise urllib.error.HTTPError(request.full_url, 301, 'Moved',
                                             {'Location': location}, None)
            return _Answer(status=302, headers={'Location': location})
        return _Answer(json.dumps(payload).encode('utf-8'))
    return open_


class AShortLinkResolvesToTheHostItRedirectsToTests(SimpleTestCase):

    def test_the_redirect_host_decides_the_version(self):
        for host, version in (('www.dofusbook.net', 'dofus3'),
                              ('retro.dofusbook.net', 'retro'),
                              ('touch.dofusbook.net', 'touch')):
            seen = []
            target = 'https://%s/desktop/fr/equipement/4455667-short/objets' % host
            with self.subTest(host=host):
                build = dofusbook_import.read_build(
                    SHORT, opener=_opener(target, _payload(version), seen))
                self.assertEqual(version, build['game_version'])
                self.assertEqual(host, build['source_host'])
                self.assertEqual([SHORT, 'https://%s/api/stuffs/x/public/4455667' % host],
                                 seen)

    def test_a_redirect_answered_as_a_response_is_read_too(self):
        build = dofusbook_import.read_build(SHORT, opener=_opener(
            'https://www.dofusbook.net/fr/stuff/4455667-x', _payload('dofus3'),
            as_error=False))
        self.assertEqual('dofus3', build['game_version'])

    def test_a_bare_or_relative_short_link_is_asked_over_https(self):
        seen = []
        dofusbook_import.resolve_short_link('d-bk.net/fr/d/zZ9q1#top', opener=_opener(
            'https://www.dofusbook.net/fr/stuff/4455667-x', seen=seen))
        self.assertEqual([SHORT], seen)

    def test_anything_but_a_dofusbook_redirect_is_refused_without_a_second_call(self):
        for location in (None, 'https://elsewhere.example/fr/stuff/4455667-x',
                         'http://www.dofusbook.net/fr/stuff/4455667-x',
                         'https://www.dofusbook.net:8443/fr/stuff/4455667-x',
                         'https://www.dofusbook.net.elsewhere.example/fr/stuff/4455667-x',
                         '/fr/stuff/4455667-x',
                         'https://www.dofusbook.net/' + 'a' * 3000):
            seen = []
            with self.subTest(location=location), self.assertRaises(ImportError_) as caught:
                dofusbook_import.read_build(SHORT, opener=_opener(location, seen=seen))
            self.assertEqual('short_link', caught.exception.reason)
            self.assertEqual([SHORT], seen)

    def test_a_short_link_to_no_build_is_refused_as_a_short_link(self):
        with self.assertRaises(ImportError_) as caught:
            dofusbook_import.read_build(SHORT, opener=_opener('https://www.dofusbook.net/fr/'))
        self.assertEqual('short_link', caught.exception.reason)

    def test_a_missing_code_or_a_network_error_says_so(self):
        def missing(request, timeout=None):
            raise urllib.error.HTTPError(request.full_url, 404, 'Not Found', {}, None)

        def down(request, timeout=None):
            raise OSError('reset')

        for opener, reason in ((missing, 'not_found'), (down, 'unreachable')):
            with self.subTest(reason=reason), self.assertRaises(ImportError_) as caught:
                dofusbook_import.read_build(SHORT, opener=opener)
            self.assertEqual(reason, caught.exception.reason)

    def test_the_default_opener_does_not_follow_the_redirect(self):
        handler = dofusbook_import._NoRedirect()
        self.assertIsNone(handler.redirect_request(
            None, None, 301, 'Moved', {}, 'https://www.dofusbook.net/fr/stuff/1-x'))
        with mock.patch.object(dofusbook_import, '_urlopen_no_redirect',
                               side_effect=OSError('offline')) as opened:
            with self.assertRaises(ImportError_):
                dofusbook_import.read_build(SHORT)
        self.assertEqual(SHORT, opened.call_args[0][0].full_url)


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class ALinkWrappedInAnotherIsReadFromInsideTests(SimpleTestCase):

    def test_the_twice_encoded_short_link_is_found(self):
        self.assertEqual(SHORT, text_build_view.lien_dans_le_lien(WRAPPED))

    def test_a_plain_wrapped_full_link_is_found(self):
        self.assertEqual(
            'https://www.dofusbook.net/fr/stuff/4455667-x',
            text_build_view.lien_dans_le_lien(
                'https://out.example/go?u=https://www.dofusbook.net/fr/stuff/4455667-x&ref=a'))

    def test_a_wrapper_with_nothing_readable_inside_stays_unread(self):
        for link in ('https://social.example/i/flow/login?next=%2Fhome',
                     'https://out.example/go?u=https%3A%2F%2Felsewhere.example%2Fb%2F1',
                     'https://out.example/' + '%25' * 50):
            with self.subTest(link=link):
                self.assertIsNone(text_build_view.lien_dans_le_lien(link))
                self.assertEqual(([], [link]), text_build_view.separe_les_liens(link)[1:])

    def test_the_paste_keeps_the_inner_link_only(self):
        self.assertEqual(([SHORT], []), text_build_view.separe_les_liens(WRAPPED)[1:])


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class TheImportPageReadsShortAndWrappedLinksTests(_ImportPage):

    def _reads_with(self, opener):
        patcher = mock.patch.object(
            text_build_view, 'read_build',
            lambda url, opener_=None: build_link_import.read(url, opener=opener))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_retro_short_link_previews_a_retro_build(self):
        seen = []
        self._reads_with(_opener('https://retro.dofusbook.net/fr/stuff/4455667-x',
                                 _payload('retro'), seen))
        page = self._post({'text': SHORT})
        self.assertEqual(1, len(_hidden(page, 'count_token')))
        self.assertEqual([('link', 'dofusbook.net', 'retro', 1, 0)], _rows())

    def test_a_wrapped_short_link_is_read_and_the_wrapper_never_fetched(self):
        seen = []
        self._reads_with(_opener('https://www.dofusbook.net/fr/stuff/4455667-x',
                                 _payload('dofus3'), seen))
        page = self._post({'text': WRAPPED})
        self.assertEqual(1, len(_hidden(page, 'count_token')))
        self.assertFalse([url for url in seen if 'social.example' in url], seen)
        self.assertEqual([('link', 'dofusbook.net', 'dofus3', 1, 0)], _rows())

    def test_a_short_link_elsewhere_explains_itself(self):
        self._reads_with(_opener('https://elsewhere.example/b/1'))
        page = self._post({'text': SHORT})
        self.assertContains(page, 'short link did not lead to a build')
        self.assertEqual([('link_failed', 'dofusbook.net', 'dofus3', 1, 0)], _rows())
