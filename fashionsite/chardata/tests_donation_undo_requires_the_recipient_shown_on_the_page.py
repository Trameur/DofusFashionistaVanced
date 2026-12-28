from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata import kofi
from chardata.kofi_fixtures import a_payload, an_account, send, with_webhook
from chardata.models import KofiDonation, KofiName, Supporter
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_only_a_superuser_decides_a_waiting_donation import ACTION, TAB


@with_webhook
class DonationRecipientTests(TestCase):

    def setUp(self):
        self.client.force_login(User.objects.create_superuser('chief', 'chief@test.local', 'pw-42-solid'))
        self.first = an_account('Willowfern')
        self.second = an_account('Pinecone')
        self.assertEqual(200, send(Client(), a_payload()).status_code)
        self.donation = KofiDonation.objects.get(user=self.first)
        self.undo = {'action': 'donation_undo', 'donation': self.donation.pk}

    def test_the_button_posts_the_number_beside_the_name(self):
        self.assertContains(self.client.get(TAB), 'data-recipient="%d"' % self.first.pk)
        self.assertIn("body.append('recipient', button.dataset.recipient)",
                      _read('static', 'chardata', 'admin_tools.js'))

    def test_the_previous_recipient_cannot_undo_the_new_link(self):
        old = dict(self.undo, recipient=self.first.pk)
        self.assertEqual(200, self.client.post(ACTION, old).status_code)
        kofi.link(self.donation.pk, self.second, only_waiting=True)
        for data in (old, self.undo, dict(self.undo, recipient='bad')):
            response = self.client.post(ACTION, data)
            self.assertEqual(404, response.status_code)
            self.assertIn('Reload the list', response.json()['error'])
            self.donation.refresh_from_db()
            self.assertEqual((self.second, KofiDonation.BY_HAND), (self.donation.user, self.donation.state))
            self.assertEqual(1, Supporter.objects.get(user=self.second).coffees)
            self.assertTrue(KofiName.objects.filter(user=self.second).exists())
        self.assertEqual(200, self.client.post(ACTION, dict(self.undo, recipient=self.second.pk)).status_code)
