# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build page says when a private build will become public, and lets its author keep it private."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils.html import escape
from django.utils.translation import gettext, override

from chardata import tests as history_tests
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.solution import set_minimal_solution
from fashionistapulp.modelresult import ModelResultMinimal

PENDING = ('Private for now: this build becomes public the first time you '
           'change its gear or search again.')
PRIVATE = 'Private: only you can open this build.'
SHARED = ('Visible to everyone: this build is in the gallery and anyone with '
          'the link can open it.')
KEEP = 'Keep it private'


class ACopySaysWhenItBecomesPublicTests(TestCase):

    _build_char_with_items = history_tests.SolutionGenerationHistoryTests._build_char_with_items
    _base_input = staticmethod(history_tests.SolutionGenerationHistoryTests._base_input)

    def setUp(self):
        self.author = User.objects.create_user('author', password='x')
        self.reader = User.objects.create_user('reader', password='x')
        _owner, self.original, hats = self._build_char_with_items()
        self.hat = hats[1]

    def _original(self, **fields):
        fields.setdefault('owner', self.author)
        Char.objects.filter(pk=self.original.pk).update(**fields)
        self.original.refresh_from_db()

    def _copy(self, path):
        self.client.post(path)
        return Char.objects.exclude(pk=self.original.pk).get()

    def _my_copy(self):
        self.client.force_login(self.author)
        return self._copy('/duplicatemyproject/%d/' % self.original.pk)

    def _someones_copy(self):
        return self._copy('/duplicatesomeonesproject/%s/' % encode_char_id(self.original.pk))

    def _page(self, char, language='en'):
        prefix = '' if language == 'en' else '/' + language
        response = self.client.get('%s/solution/%d/' % (prefix, char.pk),
                                   HTTP_ACCEPT_LANGUAGE=language)
        self.assertEqual(200, response.status_code)
        return response.content.decode('utf-8')

    def _state(self, char, language='en'):
        """The sentence and the button of the page, as its author reads them."""
        page = self._page(char, language)
        zone = page.split('link_sharing_state', 1)[1].split('</div>', 1)[0]
        with override(language):
            said = [text for text in (PENDING, PRIVATE, SHARED)
                    if gettext(text) in zone or escape(gettext(text)) in zone]
            return said, gettext(KEEP) in zone

    def _change_the_set(self, char):
        set_minimal_solution(char, ModelResultMinimal({'hat': self.hat.id}, self._base_input(), {}))
        char.refresh_from_db()

    def test_a_copy_that_will_be_public_says_so_and_can_be_kept_private(self):
        self._original(auto_publish=True, link_shared=True)
        copy = self._my_copy()
        self.assertEqual(([PENDING], True), self._state(copy))
        self._change_the_set(copy)
        self.assertTrue(copy.link_shared)
        self.assertEqual(([SHARED], False), self._state(copy))

    def test_the_button_is_tied_to_the_request_that_keeps_the_build_private(self):
        self._original(auto_publish=True, link_shared=True)
        copy = self._my_copy()
        page = self._page(copy)
        self.assertIn('$("#keep_private_button").click(keepPrivate)', page)
        self.assertIn('updateLinkSharing(false)', page.split('function keepPrivate()', 1)[1])
        body = page.split('function updateLinkSharing(', 1)[1].split('fail(', 1)[0]
        self.assertIn('/hidesharinglink/%d/' % copy.pk, body)

    def test_a_copy_of_someone_elses_build_says_so_too(self):
        self._original(link_shared=True)
        self.client.force_login(self.reader)
        self.assertEqual(([PENDING], True), self._state(self._someones_copy()))

    def test_a_copy_kept_private_stays_private_when_its_gear_changes(self):
        self._original(auto_publish=True, link_shared=True)
        copy = self._my_copy()
        self.client.post('/hidesharinglink/%d/' % copy.pk)
        copy.refresh_from_db()
        self._change_the_set(copy)
        self.assertFalse(copy.link_shared)
        self.assertEqual(([PRIVATE], False), self._state(copy))

    def test_my_copy_of_a_build_i_made_private_stays_private(self):
        self._original(auto_publish=True, link_shared=True)
        self.client.force_login(self.author)
        self.client.post('/hidesharinglink/%d/' % self.original.pk)
        copy = self._my_copy()
        self.assertEqual(([PRIVATE], False), self._state(copy))
        self._change_the_set(copy)
        self.assertFalse(copy.link_shared)

    def test_a_guests_copy_stays_private(self):
        self._original(auto_publish=True, link_shared=True)
        copy = self._someones_copy()
        self.assertEqual(([PRIVATE], False), self._state(copy))
        self._change_the_set(copy)
        self.assertFalse(copy.link_shared)

    def test_the_sentence_and_the_button_speak_every_language(self):
        self._original(auto_publish=True, link_shared=True)
        copy = self._my_copy()
        for language in ('fr', 'es', 'de', 'pt'):
            with self.subTest(language=language):
                with override(language):
                    self.assertNotEqual(PENDING, gettext(PENDING))
                    self.assertNotEqual(KEEP, gettext(KEEP))
                self.assertEqual(([PENDING], True), self._state(copy, language))
