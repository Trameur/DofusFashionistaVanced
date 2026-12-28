# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""After a new address is saved, the page tells to open the link and press the button."""
from django.test import TestCase

from chardata.account_deletion_fixtures import a_password_account

SAYS = {'en': 'press the button', 'fr': 'clique sur le bouton', 'de': 'klicke auf der Seite auf den Button',
        'es': 'pulsa el botón', 'pt': 'clique no botão'}


class TheAddressNoticeNamesTheButtonTests(TestCase):

    def test_in_each_language(self):
        for language, text in SAYS.items():
            with self.subTest(language=language):
                user = a_password_account('reader-%s' % language, '%s@test.local' % language)
                self.client.force_login(user)
                answer = self.client.post('/saveaccount/', {
                    'alias': '', 'email': 'new-%s@test.local' % language, 'email_shown': user.email},
                    headers={'accept-language': language})
                notice = answer.json()['email_notice']
                self.assertIn('new-%s@test.local' % language, notice)
                self.assertIn(text, notice)
