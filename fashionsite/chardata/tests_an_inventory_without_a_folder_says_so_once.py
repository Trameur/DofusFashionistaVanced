# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An inventory without a folder says so once, in every language."""
from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_view import LOCALIZED_UI


class EmptyInventoryTests(TestCase):

    def test_the_message_appears_once(self):
        self.client.force_login(User.objects.create_user('collector', password='x'))
        for language, text in LOCALIZED_UI.items():
            with self.subTest(language=language):
                page = self.client.get('/inventory/' if language == 'en' else '/%s/inventory/' % language)
                self.assertContains(page, text['folders_none'], count=1)
