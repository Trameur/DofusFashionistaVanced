# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A request the site refuses is answered by a page of the site, in the language of the reader."""
import json
import os
import re
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import resolve

PAGE = {'HTTP_ACCEPT': 'text/html,application/xhtml+xml,*/*;q=0.8', 'HTTP_ACCEPT_LANGUAGE': 'en'}
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def heading(page):
    return re.search(r'<h1[^>]*>(.*?)</h1>', page.content.decode(), re.S).group(1).strip()


def words(answer):
    # The minifier writes the empty tags of a page around a bare answer
    return re.sub(r'<[^>]*>', '', answer.content.decode())


class RefusedRequestTests(TestCase):

    def test_an_address_that_only_answers_a_form_says_so_in_five_languages(self):
        headings = set()
        for prefix in ('', '/fr', '/es', '/de', '/pt'):
            for version in ('', '/retro', '/touch'):
                with self.subTest(prefix=prefix, version=version):
                    page = self.client.get(prefix + version + '/createproject/', **PAGE)
                    self.assertEqual(405, page.status_code)
                    self.assertEqual('POST', page['Allow'])
                    self.assertIn('href="%s/"' % (prefix + version), page.content.decode())
                    headings.add(heading(page))
        self.assertEqual(5, len(headings))

    @override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=2000)
    def test_a_text_too_large_is_named_and_the_form_is_one_click_away(self):
        page = self.client.post('/import/text/', {'text': 'x' * 3000},
                                HTTP_REFERER='http://testserver/import/text/', **PAGE)
        self.assertContains(page, 'too large', status_code=400)
        self.assertContains(page, 'href="/import/text/"', status_code=400)

    def test_too_many_boxes_on_the_setup_page_are_explained_on_a_page(self):
        with patch('chardata.create_project_view.within_focus_limit', return_value=False):
            page = self.client.post('/fr/createproject/', {'char_class': 'Iop', 'char_level': '200'}, **PAGE)
        self.assertEqual(400, page.status_code)
        self.assertIn('fm-page-art', page.content.decode())
        self.assertRegex(page.content.decode(), r'<p[^>]*>\s*[^<]*\d+[^<]*</p>')

    def test_the_page_of_a_signed_in_reader_is_kept_by_nobody_and_framed_by_nobody(self):
        self.client.force_login(User.objects.create_user('someone', 's@example.com', 'x'))
        page = self.client.get('/createproject/', **PAGE)
        self.assertEqual(405, page.status_code)
        self.assertEqual('private, no-store', page['Cache-Control'])
        self.assertTrue(page['X-Frame-Options'])

    @override_settings(DEBUG=False, ALLOWED_HOSTS=['testserver'])
    def test_a_refused_host_still_gets_a_plain_answer(self):
        page = self.client.get('/', HTTP_HOST='elsewhere.example', **PAGE)
        self.assertEqual(400, page.status_code)
        self.assertNotContains(page, 'elsewhere', status_code=400)

    def test_a_script_keeps_an_answer_it_can_read(self):
        asked = self.client.get('/createproject/', HTTP_X_REQUESTED_WITH='XMLHttpRequest', **PAGE)
        self.assertEqual((405, ''), (asked.status_code, words(asked)))
        with override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=10):
            answer = self.client.post('/import/text/', {'text': 'x' * 3000}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(400, answer.status_code)
        self.assertTrue(json.loads(answer.content)['message'])


class OtherProgramsKeepTheirAnswersTests(TestCase):

    ROUTES = ('/webhooks/kofi/', '/csp-report/', '/seen/', '/import/build/', '/api/v1/import/validate/')

    def test_a_refused_method_is_answered_in_the_same_bytes_whatever_is_accepted(self):
        for path in self.ROUTES:
            with self.subTest(path=path):
                self.assertTrue(resolve(path).func.csrf_exempt)
                for method in ('get', 'put'):
                    plain = getattr(self.client, method)(path, HTTP_ACCEPT='*/*')
                    page = getattr(self.client, method)(path, **PAGE)
                    self.assertEqual(plain.status_code, page.status_code)
                    if plain.status_code in (400, 405):
                        self.assertEqual(plain.content, page.content)
                        self.assertEqual(plain.get('Allow'), page.get('Allow'))
                        self.assertNotIn(b'fm-page-art', page.content)

    def test_a_body_too_large_keeps_the_plain_answer(self):
        with override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=10):
            page = self.client.post('/seen/', {'path': 'x' * 3000}, **PAGE)
        self.assertNotIn(b'fm-page-art', page.content)

    def test_a_refused_report_keeps_its_short_answer(self):
        answer = self.client.post('/csp-report/', b'nothing', content_type='application/csp-report', **PAGE)
        self.assertEqual((400, 'unreadable'), (answer.status_code, words(answer)))


class PagesOfTheFrontServerTests(SimpleTestCase):

    def setUp(self):
        with open(os.path.join(ROOT, 'docker', 'nginx.conf'), encoding='utf-8') as handle:
            self.config = handle.read()

    def test_its_own_limit_has_a_page_and_the_busy_page_of_the_site_passes_through(self):
        location = re.search(r'limit_req zone=solver.*?\n        \}', self.config, re.S).group(0)
        own = re.search(r'limit_req_status (\d+);', location).group(1)
        self.assertNotEqual('429', own)
        self.assertIn('error_page %s = @too_many_searches;' % own, location)
        self.assertNotRegex(location, r'error_page[^;=]*\b429\b')

    def test_an_import_too_large_has_a_page(self):
        location = re.search(r'location ~ \S+import/text/\$ \{.*?\n        \}', self.config, re.S).group(0)
        self.assertIn('error_page 413 = @too_large;', location)

    def test_each_page_speaks_the_five_languages_and_fits_in_one_directive(self):
        for name, status in (('too_many_searches', 429), ('too_large', 413)):
            with self.subTest(name=name):
                block = re.search(r"location @%s \{(.*?)return %d '([^'$\\]*)';\n        \}" % (name, status),
                                  self.config, re.S)
                self.assertIn('default_type text/html;', block.group(1))
                self.assertIn('charset utf-8;', block.group(1))
                self.assertEqual(['en', 'fr', 'es', 'pt', 'de'], re.findall(r'<p lang="(\w+)">', block.group(2)))
                # nginx refuses a longer parameter
                self.assertLess(len(block.group(2).encode('utf-8')), 4000)
