# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An account page left open since an address change does not ask for the former address again."""
from django.core import mail
from django.test import TestCase

from chardata.account_deletion_fixtures import ADDRESS, a_password_account

FORMER = 'former@test.local'


class APageLeftOpenChangesNoAddressTests(TestCase):

    def setUp(self):
        self.client.force_login(a_password_account())

    def save(self, address, shown):
        return self.client.post('/saveaccount/', {
            'alias': 'Holder', 'email': address, 'email_shown': shown}).json()

    def test_the_address_the_page_showed_is_not_a_request(self):
        answer = self.save(FORMER, FORMER)
        self.assertEqual((ADDRESS, ''), (answer['email'], answer['email_notice']))
        self.assertEqual([], mail.outbox)

    def test_an_address_typed_over_it_is_one(self):
        for shown in (ADDRESS, FORMER):
            mail.outbox.clear()
            self.assertIn('new@test.local', self.save('new@test.local', shown)['email_notice'])
            self.assertEqual([['new@test.local']], [message.to for message in mail.outbox])

    def test_the_page_sends_the_address_it_showed(self):
        page = self.client.get('/manageaccount/').content.decode()
        form = page[page.index('id="main_form"'):]
        self.assertIn('name="email_shown"', form[:form.index('</form>')])
        self.assertEqual(2, page.count("#email, #email-shown"))
