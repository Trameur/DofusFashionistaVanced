# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A reset link that no longer works says so and leads to a new one."""
from django.test import TestCase
from django.urls import reverse

from chardata.account_deletion_fixtures import a_password_account
from chardata.login_view import _generate_token_for_password_reset

SAYS = {'en': 'This link has expired or was already used.', 'fr': 'Ce lien a expiré ou a déjà servi.',
        'de': 'Dieser Link ist abgelaufen', 'es': 'Este enlace ha caducado', 'pt': 'Este link expirou'}


class AnExpiredResetLinkOffersANewOneTests(TestCase):

    def setUp(self):
        self.user = a_password_account()

    def link(self, username, token='dead-token'):
        return reverse('recover_password', args=(username, token))

    def test_a_used_link_leads_to_a_new_one(self):
        link = self.link(self.user.username, _generate_token_for_password_reset(
            self.user.username, self.user.password, self.user.email))
        self.user.set_password('changed-since')
        self.user.save()
        for answer in (self.client.get(link), self.client.post(link, {'new_password': 'x' * 9})):
            self.assertContains(answer, SAYS['en'], status_code=403)
            self.assertContains(answer, 'href="%s"' % reverse('recover_password_email_page'), status_code=403)
            self.assertContains(answer, 'noindex', status_code=403)

    def test_every_dead_link_gets_the_same_page(self):
        closed = a_password_account('closed', 'closed@test.local')
        closed.set_unusable_password()
        closed.save()
        for username in (self.user.username, 'closed', 'nobody'):
            answer = self.client.get(self.link(username))
            self.assertEqual(403, answer.status_code)
            self.assertTemplateUsed(answer, 'chardata/password_link_expired.html')

    def test_the_page_speaks_each_language(self):
        for language, text in SAYS.items():
            with self.subTest(language=language):
                answer = self.client.get(self.link('nobody'), headers={'accept-language': language})
                self.assertContains(answer, text, status_code=403)
