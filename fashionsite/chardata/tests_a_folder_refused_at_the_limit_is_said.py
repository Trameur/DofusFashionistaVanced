# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A folder asked for at the limit, from a page opened earlier, is refused in words on the page that answers."""
from html import unescape

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_view import LOCALIZED_UI, MAX_FOLDERS_PER_VERSION
from chardata.models import InventoryFolder
from chardata.wakfu_flag_for_tests import wakfu_flag


class AFolderRefusedAtTheLimitTests(TestCase):

    def setUp(self):
        self.enterContext(wakfu_flag(True))
        self.owner = User.objects.create_user('hoarder', password='pw')
        self.client.force_login(self.owner)

    def fill(self, version, room=0):
        InventoryFolder.objects.bulk_create(
            InventoryFolder(user=self.owner, name='Stock %d' % number, game_version=version)
            for number in range(MAX_FOLDERS_PER_VERSION - room))

    def said(self, page, language, name):
        return unescape(page.content.decode('utf-8')).count(LOCALIZED_UI[language]['folder_refused'] % {
            'name': name, 'limit': MAX_FOLDERS_PER_VERSION})

    def test_the_refusal_is_said_once_in_five_languages_on_both_games(self):
        for version, game in (('dofus3', ''), ('retro', '/retro'), ('wakfu', '/wakfu')):
            self.fill(version)
            for language in LOCALIZED_UI:
                with self.subTest(version=version, language=language):
                    start = ('' if language == 'en' else '/' + language) + game
                    page = self.client.post(start + '/inventory/folder/add/', {'name': 'One & more'}, follow=True)
                    self.assertEqual(1, self.said(page, language, 'One & more'))
                    self.assertEqual(0, self.said(
                        self.client.get(start + '/inventory/'), language, 'One & more'))
            self.assertEqual(MAX_FOLDERS_PER_VERSION,
                             InventoryFolder.objects.filter(game_version=version).count())

    def test_the_last_folder_and_an_empty_name_are_not_called_refused(self):
        self.fill('dofus3', room=1)
        for name in ('  ', 'The last'):
            page = self.client.post('/inventory/folder/add/', {'name': name}, follow=True)
            self.assertNotContains(page, 'class="inv-notice"')

    def test_a_script_that_asks_gets_its_answer_and_leaves_no_message_behind(self):
        self.fill('dofus3')
        answer = self.client.post('/inventory/folder/add/', {'name': 'More', 'json': 1})
        self.assertEqual(400, answer.status_code)
        self.assertEqual(0, self.said(self.client.get('/inventory/'), 'en', 'More'))
