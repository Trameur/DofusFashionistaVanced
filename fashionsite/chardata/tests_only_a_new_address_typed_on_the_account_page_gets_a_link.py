from django.core import mail
from django.test import TestCase

from chardata.account_deletion_fixtures import ADDRESS, a_password_account
from chardata.models import UserAlias


class AddressOnAnOlderPageTests(TestCase):

    def test_a_page_without_the_displayed_address_still_saves_the_alias(self):
        user = a_password_account()
        self.client.force_login(user)
        answer = self.client.post('/saveaccount/', {
            'alias': 'Birch', 'email': 'former@test.local'}).json()
        self.assertEqual('Birch', UserAlias.objects.get(user=user).alias)
        self.assertEqual((ADDRESS, ''), (answer['email'], answer['email_notice']))
        self.assertEqual([], mail.outbox)

    def test_an_empty_displayed_address_allows_the_first_address(self):
        self.client.force_login(a_password_account(address=''))
        self.client.post('/saveaccount/', {'alias': 'Holder', 'email': ADDRESS, 'email_shown': ''})
        self.assertEqual([[ADDRESS]], [message.to for message in mail.outbox])
