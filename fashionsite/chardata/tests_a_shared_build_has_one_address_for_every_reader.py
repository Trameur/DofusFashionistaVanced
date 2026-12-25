# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Public links, including links sent by mail, agree even when the name cannot be a slug."""
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import Client

from chardata.encoded_char_id import encode_char_id
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _a_build
from chardata.tests_a_page_in_five_languages_says_so import (
    LANGUAGES, _alternates_of, _canonical_of)
from chardata.tests_every_hub_page_previews_itself import _meta
from chardata.url_language import SITE_URL
from chardata.wakfu_solution_for_tests import ResultPageCase


class ASharedBuildHasOneAddressForEveryReaderTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.char.link_shared = True
        self.char.save()
        self.code = encode_char_id(self.char.pk)
        self.reader = Client()

    def test_the_old_wakfu_address_opens_and_every_published_link_agrees(self):
        for name, old, slug in (('login', 'login', 'login-build'), ('', 'shared', 'iop-110')):
            with self.subTest(name=name):
                self.char.char_name = name
                self.char.save()
                expected = SITE_URL + '/wakfu/s/%s/%s/' % (slug, self.code)
                page = self.reader.get('/wakfu/s/%s/%s/' % (old, self.code))
                self.assertEqual(200, page.status_code)
                html = page.content.decode()
                self.assertEqual(expected, _canonical_of(html))
                self.assertEqual(expected, _meta(html, 'og:url'))
                self.assertEqual(expected, page.context['initial_link'])
                owner = self.client.get(self.path('solution'))
                self.assertEqual(expected, owner.context['share_url'])
                self.assertContains(self.reader.get('/sitemap-pages.xml'), '<loc>%s</loc>' % expected)
                cache.clear()
                rows = self.reader.get('/api/v1/shared-builds/?game_version=wakfu')
                self.assertEqual(expected, rows.json()['results'][0]['url'])

    def test_one_canonical_needs_no_alternates_and_keeps_the_language_selector(self):
        path = '/wakfu/s/Braise/%s/' % self.code
        for prefix in ('', '/fr', '/de'):
            page = self.reader.get(prefix + path)
            html = page.content.decode()
            self.assertEqual(SITE_URL + path, _canonical_of(html))
            self.assertEqual({}, _alternates_of(html))
            self.assertEqual(set(LANGUAGES), set(page.context['alternate_urls']))

    def test_dot_segments_are_replaced_in_the_api_the_page_and_comment_mail(self):
        self.owner.email = 'author@example.test'
        self.owner.save()
        self.reader.force_login(get_user_model().objects.create_user('moon_reader'))
        for name in ('.', '..'):
            char = _a_build(self.owner, name)
            code = encode_char_id(char.pk)
            path = '/s/iop-200/%s/' % code
            expected = SITE_URL + path
            api = self.reader.get('/api/v1/shared-builds/%s/' % code)
            self.assertEqual(expected, api.json()['url'])
            self.assertEqual(expected, _canonical_of(self.reader.get(path).content.decode()))
            response = self.reader.post('/postcomment/%d/' % char.pk, {'content': 'Hello ' + code})
            self.assertEqual(200, response.status_code)
            self.assertIn(expected, mail.outbox[-1].body)
