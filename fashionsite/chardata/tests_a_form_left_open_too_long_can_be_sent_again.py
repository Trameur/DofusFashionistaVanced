# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A page left open too long: its form comes back filled in and ready to send, and its scripts take the current token."""
import json
import os
import shutil
import subprocess
import tempfile

from django.contrib.auth.models import User
from django.test import Client, SimpleTestCase, TestCase
from django.urls import get_resolver
from bs4 import BeautifulSoup

from chardata.expired_page_view import ACCOUNT_ACTIONS, DELETIONS, MOST_CHARACTERS_SENT_BACK

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = 'http://testserver'
TYPED = 'Gobball Headgear\r\n\r\n  "Cape" & <Belt>'

_BROWSER = r"""
var listeners = {}, prefilter = null, input = {value: 'old'};
var document = {
    cookie: 'theme=dark; csrftoken=current',
    querySelectorAll: function() { return [input]; },
    addEventListener: function(name, run) { listeners[name] = run; }
};
var window = {addEventListener: document.addEventListener};
var $ = {ajaxPrefilter: function(run) { prefilter = run; }};
function sent(options) { prefilter(options); return options.data; }
"""


class FormSentAgainTests(TestCase):

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def send(self, path, data, **headers):
        headers.setdefault('HTTP_ORIGIN', HOST)
        headers.setdefault('HTTP_ACCEPT_LANGUAGE', 'en')
        return self.client.post(path, data, **headers)

    def test_what_was_typed_comes_back_and_passes_the_second_time(self):
        for prefix in ('', '/fr', '/retro', '/de/touch'):
            with self.subTest(prefix=prefix):
                path = prefix + '/import/text/'
                page = self.send(path, {'text': TYPED, 'tick': ['a', 'b']})
                self.assertEqual(403, page.status_code)
                self.assertIn('no-store', page['Cache-Control'])
                form = BeautifulSoup(page.content, 'html.parser').find(id='send-again')
                self.assertEqual(path, form['action'])
                fields = [(field['name'], field.get('value') or field.text.removeprefix('\n'))
                          for field in form.select('[name]')]
                self.assertIn(('text', TYPED.replace('\r\n', '\n')),
                              [(name, value.replace('\r\n', '\n')) for name, value in fields])
                self.assertEqual(['a', 'b'], [value for name, value in fields if name == 'tick'])
                self.assertEqual(200, self.send(path, dict(fields)).status_code)

    def test_the_page_is_in_the_language_of_the_reader(self):
        titles = {self.send(prefix + '/import/text/', {}).content.decode().split('<h1')[1].split('</h1>')[0]
                  for prefix in ('', '/fr', '/es', '/de', '/pt')}
        self.assertEqual(5, len(titles))

    def test_a_form_that_another_site_sent_is_not_offered_again(self):
        for origin in ('https://elsewhere.example', 'null', ''):
            with self.subTest(origin=origin):
                page = self.send('/import/text/', {'text': TYPED}, HTTP_ORIGIN=origin)
                self.assertEqual(403, page.status_code)
                self.assertNotContains(page, 'send-again', status_code=403)
                self.assertNotContains(page, 'Gobball', status_code=403)

    def test_the_other_scheme_is_another_site(self):
        for secure, origin, offered in ((True, HOST, False), (True, 'https://testserver', True),
                                        (False, 'https://testserver', False)):
            with self.subTest(secure=secure, origin=origin):
                page = self.send('/import/text/', {'text': TYPED}, HTTP_ORIGIN=origin, secure=secure)
                self.assertEqual((403, offered), (page.status_code, b'send-again' in page.content))

    def test_a_text_past_the_ceiling_is_not_sent_back(self):
        room = MOST_CHARACTERS_SENT_BACK - len('text')
        for length, offered in ((room, True), (room + 1, False)):
            with self.subTest(length=length):
                page = self.send('/import/text/', {'text': 'x' * length})
                self.assertEqual((403, offered), (page.status_code, b'send-again' in page.content))

    def test_a_password_is_never_written_back(self):
        page = self.send('/register/', {'username': 'someone', 'password': 'a secret one'},
                         HTTP_REFERER=HOST + '/login_page/')
        self.assertNotContains(page, 'a secret one', status_code=403)
        self.assertNotContains(page, 'send-again', status_code=403)
        self.assertContains(page, 'href="/login_page/"', status_code=403)

    def test_an_account_action_is_not_offered_again(self):
        self.client.force_login(User.objects.create_user('someone', 's@example.com', 'x'))
        for path in ('/saveaccount/', '/delete_account/', '/settings/save/', '/settings/swap/'):
            with self.subTest(path=path):
                self.assertNotContains(self.send(path, {'email': 'a@example.com'}), 'send-again', status_code=403)

    def test_a_deletion_is_done_from_the_page_that_names_what_goes(self):
        for path in ('/confirm_account_deletion/x/', '/deleteprojects/', '/deletecomment/1/', '/fr/workshop/clear/',
                     '/admin-tools/import-failures/1/delete/', '/disconnect/google-oauth2/'):
            with self.subTest(path=path):
                page = self.send(path, {'understood': 'on'}, HTTP_REFERER=HOST + '/the/page/')
                self.assertNotContains(page, 'send-again', status_code=403)
                self.assertContains(page, 'href="/the/page/"', status_code=403)

    def test_every_route_named_in_the_lists_exists(self):
        resolver = get_resolver()
        routes = set(resolver.reverse_dict) | set(resolver.namespace_dict['social'][1].reverse_dict)
        self.assertEqual(set(), (ACCOUNT_ACTIONS | DELETIONS) - routes)

    def test_a_link_back_never_leaves_the_site(self):
        page = self.send('/register/', {'password': 'x'}, HTTP_REFERER='https://elsewhere.example/page')
        self.assertNotContains(page, 'elsewhere.example', status_code=403)
        page = self.send('/register/', {'password': 'x'}, HTTP_REFERER=HOST + '//elsewhere.example/page')
        self.assertNotContains(page, 'href="//', status_code=403)

    def test_a_script_reads_the_reason_and_has_a_token_for_the_next_try(self):
        for header in ({'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}, {'HTTP_SEC_FETCH_DEST': 'empty'}):
            with self.subTest(header=header):
                self.client.cookies.clear()
                answer = self.send('/fr/setitemlocked/1/', {}, **header)
                self.assertEqual(403, answer.status_code)
                self.assertTrue(answer.json()['message'])
                self.assertNotIn('Try again', answer.json()['message'])
                self.assertTrue(self.client.cookies['csrftoken'].value)

    def test_a_page_fetched_by_the_service_worker_is_still_a_page(self):
        page = self.send('/import/text/', {'text': TYPED}, HTTP_SEC_FETCH_DEST='empty',
                         HTTP_ACCEPT='text/html,application/xhtml+xml,*/*;q=0.8')
        self.assertContains(page, 'send-again', status_code=403)


class CurrentTokenTests(SimpleTestCase):

    def run_script(self, body):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        with open(os.path.join(HERE, 'static', 'chardata', 'fresh_token.js'), encoding='utf-8') as handle:
            source = '\n'.join([_BROWSER, handle.read(),
                                'console.log(JSON.stringify((function() {%s})()));' % body])
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
            handle.write(source)
        try:
            done = subprocess.run([node, handle.name], capture_output=True, text=True)
        finally:
            os.unlink(handle.name)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        return json.loads(done.stdout)

    def test_a_form_takes_the_current_token_when_the_reader_comes_back_or_sends_it(self):
        for event in ('submit', 'focus', 'pageshow', 'visibilitychange'):
            with self.subTest(event=event):
                self.assertEqual('current', self.run_script("listeners.%s(); return input.value;" % event))

    def test_a_script_sends_the_current_token(self):
        self.assertEqual(['a=1&csrfmiddlewaretoken=current&b=2', 'csrfmiddlewaretoken=old', 'csrfmiddlewaretoken=old'],
                         self.run_script("""
            return [sent({type: 'POST', data: 'a=1&csrfmiddlewaretoken=old&b=2'}),
                    sent({type: 'POST', data: 'csrfmiddlewaretoken=old', crossDomain: true}),
                    sent({type: 'GET', data: 'csrfmiddlewaretoken=old'})];"""))

    def test_a_browser_without_the_cookie_keeps_the_token_of_the_page(self):
        self.assertEqual(['old', 'csrfmiddlewaretoken=old'], self.run_script("""
            document.cookie = '';
            listeners.submit();
            return [input.value, sent({type: 'POST', data: 'csrfmiddlewaretoken=old'})];"""))


class AccountPageTests(TestCase):

    def test_the_pages_of_the_account_keep_the_token_they_were_opened_with(self):
        self.client.force_login(User.objects.create_user('someone', 's@example.com', 'x'))
        for path in ('/manageaccount/', '/settings/'):
            self.assertNotContains(self.client.get(path), 'fresh_token')
        self.assertContains(self.client.get('/about/'), 'fresh_token')
