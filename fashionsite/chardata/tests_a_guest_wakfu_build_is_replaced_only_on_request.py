# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every door that makes a Wakfu build asks a guest before replacing the one they hold."""

import json
from html.parser import HTMLParser

from django.test import Client

from chardata import wakfu_build_file
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import ResultPageCase

BROWSER = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
KEPT = 'id="guest-replace-kept"'


class _Hidden(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sent = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'input' and attrs.get('type') == 'hidden':
            self.sent[attrs['name']] = attrs['value']


class AGuestWakfuBuildIsReplacedOnlyOnRequestTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.char.link_shared = True
        self.char.save()
        self.doors = {
            'setup form': ('/wakfu/createproject/', wakfu_form()),
            'file': ('/wakfu/import/text/', {
                'text': json.dumps(wakfu_build_file.export_build(self.char)), 'confirm': '1'}),
            'copy': ('/wakfu/duplicatesomeonesproject/%s/' % encode_char_id(self.char.id), {}),
        }
        self.client = Client(HTTP_USER_AGENT=BROWSER)

    def held(self):
        return self.client.session.get('char_ids', {}).get('wakfu')

    def start(self):
        path, data = self.doors['copy']
        self.assertEqual(302, self.client.post(path, data).status_code)
        self.assertIsNotNone(self.held())
        return self.held()

    def test_every_door_makes_a_first_build_without_asking(self):
        for name, (path, data) in self.doors.items():
            self.client = Client(HTTP_USER_AGENT=BROWSER)
            with self.subTest(door=name):
                self.assertEqual(302, self.client.post(path, data).status_code)
                self.assertIsNotNone(self.held())

    def test_every_door_keeps_the_build_and_shows_where_it_is(self):
        mine = self.start()
        before = Char.objects.count()
        for name, (path, data) in self.doors.items():
            with self.subTest(door=name):
                page = self.client.post(path, data)
                self.assertContains(page, KEPT)
                self.assertContains(page, 'href="/wakfu/loadproject/%d/"' % mine)
                self.assertEqual((before, mine), (Char.objects.count(), self.held()))
        self.assertEqual(200, self.client.get('/wakfu/solution/%d/' % mine).status_code)

    def test_the_replace_button_sends_the_same_request_again(self):
        self.start()
        for name, (path, data) in self.doors.items():
            with self.subTest(door=name):
                mine = self.held()
                page = self.client.post(path, data).content.decode('utf-8')
                form = page[page.index('id="guest-replace-login"'):]
                form = form[form.index('<form'):form.index('</form>')]
                fields = _Hidden()
                fields.feed(form)
                self.assertEqual(302, self.client.post(path, fields.sent).status_code)
                self.assertNotEqual(mine, self.held())

    def test_a_page_left_open_cannot_replace_a_later_build(self):
        first = self.start()
        path, _data = self.doors['copy']
        self.client.post(path, {'replace_guest_build': str(first)})
        second = self.held()
        self.assertNotEqual(first, second)
        self.assertContains(self.client.post(path, {'replace_guest_build': str(first)}), KEPT)
        self.assertEqual(second, self.held())

    def test_an_account_is_never_asked(self):
        self.client.force_login(self.owner)
        path, data = self.doors['copy']
        for _turn in range(2):
            self.assertEqual(302, self.client.post(path, data).status_code)
