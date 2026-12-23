# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The home page, quick start, sentence and import forms carry the gallery box of the setup page."""
import re

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import user_preferences
from chardata.models import Char

BOX = re.compile(r'<input\b[^>]*\bname="?publish"?(?=[\s>])[^>]*>')
GEAR = 'Gelano\nTynril Hat'


class EveryFormThatStartsABuildSaysWhoWillSeeItTests(TestCase):

    def setUp(self):
        self.player = User.objects.create_user('player', 'player@test.local', 'pw-42-solid')

    def _pages(self):
        return {
            'home': self.client.get('/'),
            'quick start': self.client.get('/quickstart/'),
            'sentence': self.client.post('/smartbuild/', {'q': 'cra fire 200'}),
            'import': self.client.post('/import/text/', {'text': GEAR}),
        }

    def _boxes(self, response):
        self.assertEqual(200, response.status_code)
        return BOX.findall(response.content.decode('utf-8'))

    def test_a_player_signed_in_sees_the_box_ticked_as_the_account_says(self):
        self.client.force_login(self.player)
        for wanted in (True, False):
            user_preferences.set_flag(self.player, user_preferences.PUBLISH_NEW_BUILDS, wanted)
            for name, response in self._pages().items():
                with self.subTest(page=name, wanted=wanted):
                    boxes = self._boxes(response)
                    self.assertEqual(1, len(boxes))
                    self.assertEqual(wanted, 'checked' in boxes[0])

    def test_a_visitor_has_no_box(self):
        for name, response in self._pages().items():
            with self.subTest(page=name):
                self.assertEqual([], self._boxes(response))

    def test_the_box_of_the_import_decides(self):
        self.client.force_login(self.player)
        form = {'text': GEAR, 'confirm': '1', 'char_class': 'Cra', 'level': '200',
                'publish_choice': '1'}
        self.client.post('/import/text/', form)
        self.client.post('/import/text/', dict(form, publish='on'))
        self.assertEqual([False, True], [
            char.link_shared for char in Char.objects.order_by('id')])
