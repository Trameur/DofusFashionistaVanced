# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Linking from the waiting list takes a donation that still waits, and leaves one already decided."""
from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata.kofi_fixtures import a_payload, an_account, send, with_webhook
from chardata.models import KofiDonation, Supporter


@with_webhook
class ADonationIsLinkedFromTheWaitingListOnceTests(TestCase):

    def setUp(self):
        self.client.force_login(User.objects.create_superuser('boss', 'boss@example.test', 'pw-42-solid'))
        self.donor = an_account('Reed')
        payload = a_payload()
        send(Client(), payload)
        self.donation = KofiDonation.objects.get(transaction_id=payload['kofi_transaction_id'])

    def post(self, action, **data):
        return self.client.post('/admin-supporter-action/', {**data, 'action': action, 'donation': self.donation.pk})

    def test_a_donation_kept_anonymous_stays_so(self):
        self.assertEqual(200, self.post('donation_anonymous').status_code)
        self.assertEqual(404, self.post('donation_link', account='Reed').status_code)
        self.donation.refresh_from_db()
        self.assertIsNone(self.donation.user)
        self.assertEqual([None], list(Supporter.objects.values_list('user_id', flat=True)))

    def test_a_waiting_donation_is_linked(self):
        self.assertEqual(200, self.post('donation_link', account='Reed').status_code)
        self.donation.refresh_from_db()
        self.assertEqual(self.donor, self.donation.user)
