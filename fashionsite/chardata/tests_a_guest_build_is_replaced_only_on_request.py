# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every door that makes a build asks a guest before replacing the one they hold."""

import html
import re

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.anon_projects import get_anon_char_id
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from fashionistapulp.structure import get_structure

_HIDDEN = re.compile(r'<input name="([^"]+)" type="hidden" value="([^"]*)"')


def _hat():
    structure = get_structure('dofus3')
    return next(structure.get_item_name_in_language(item, 'en')
                for item in structure.types[200]['Hat'] if not item.removed)


class GuestBuildIsReplacedOnlyOnRequestTests(TestCase):

    DOORS = {
        'quick start': ('/quickstart/', {'char_class': 'Cra', 'char_level': '60',
                                         'element': 'agi', 'play_style': 'pvm'}),
        'smart build': ('/smartbuild/', {'q': 'Cra 150 agility', 'confirm': '1'}),
        'text import': ('/import/text/', {'text': None, 'confirm': '1',
                                          'char_class': 'Cra', 'level': '150'}),
        'setup form': ('/createproject/', {'charname': 'Second', 'charclass': 'Cra',
                                           'level': '150', 'where_to_go': 'wizard'}),
    }

    def _held(self):
        request = self.client.get('/faq/').wsgi_request
        return get_anon_char_id(request, 'dofus3')

    def _start(self):
        self.client.post('/quickstart/', {'char_class': 'Iop', 'char_level': '50',
                                          'element': 'str'})
        held = self._held()
        self.assertIsNotNone(held)
        return held

    def _doors(self):
        for name, (path, data) in self.DOORS.items():
            data = {key: '<Mine> & co\r\n%s' % _hat() if value is None else value
                    for key, value in data.items()}
            yield name, path, data
        owner = User.objects.create_user('owner', 'owner@test.local', 'pw-42-solid')
        shared = Char.objects.get(pk=self._held())
        shared.pk = None
        shared.owner, shared.link_shared, shared.name = owner, True, 'Shared one'
        shared.save()
        yield 'copy of a shared build', '/duplicatesomeonesproject/%s/' % encode_char_id(
            shared.pk), {}

    def test_every_door_keeps_the_build_and_shows_where_it_is(self):
        held = self._start()
        for name, path, data in self._doors():
            with self.subTest(door=name):
                before = Char.objects.count()
                page = self.client.post(path, data)
                self.assertEqual(page.status_code, 200)
                self.assertContains(page, 'id="guest-replace-kept"')
                self.assertContains(page, 'href="/loadproject/%d/"' % held)
                self.assertContains(page, 'id="guest-replace-login"')
                self.assertEqual(Char.objects.count(), before)
                self.assertEqual(self._held(), held)

    def test_the_replace_button_sends_the_same_request_again(self):
        self._start()
        for name, path, data in self._doors():
            with self.subTest(door=name):
                held = self._held()
                page = self.client.post(path, data).content.decode('utf-8')
                form = page[page.index('id="guest-replace-login"'):]
                form = form[form.index('<form'):form.index('</form>')]
                self.assertIn('action="%s"' % path, form)
                again = self.client.post(path, {
                    field: html.unescape(value) for field, value in _HIDDEN.findall(form)})
                self.assertEqual(again.status_code, 302, name)
                self.assertNotEqual(self._held(), held)

    def test_a_page_left_open_cannot_replace_a_later_build(self):
        first = self._start()
        path, data = self.DOORS['quick start']
        self.client.post(path, dict(data, replace_guest_build=str(first)))
        second = self._held()
        self.assertNotEqual(second, first)
        page = self.client.post(path, dict(data, replace_guest_build=str(first)))
        self.assertContains(page, 'id="guest-replace-kept"')
        self.assertEqual(self._held(), second)

    def test_a_build_on_another_version_is_not_in_the_way(self):
        self._start()
        path, data = self.DOORS['quick start']
        self.assertEqual(self.client.post('/touch' + path, data).status_code, 302)

    def test_an_account_is_never_asked(self):
        self.client.force_login(User.objects.create_user('own', 'own@test.local', 'pw-42-solid'))
        path, data = self.DOORS['quick start']
        for _turn in range(2):
            self.assertEqual(self.client.post(path, data).status_code, 302)

    def test_the_posted_text_is_escaped_in_the_page(self):
        self._start()
        page = self.client.post('/smartbuild/', {
            'q': 'Cra 150 agility "><script>x</script>', 'confirm': '1'})
        self.assertContains(page, 'id="guest-replace-kept"')
        self.assertNotContains(page, '<script>x</script>')

    def test_quick_start_and_smart_build_say_a_build_exists_before_the_click(self):
        for path in ('/quickstart/', '/smartbuild/'):
            self.assertNotContains(self.client.get(path), 'already have a build')
        self._start()
        for path in ('/quickstart/', '/smartbuild/'):
            page = self.client.get(path)
            self.assertContains(page, 'You already have a build on Dofus 3')
            self.assertContains(page, '/loadprojects/')
