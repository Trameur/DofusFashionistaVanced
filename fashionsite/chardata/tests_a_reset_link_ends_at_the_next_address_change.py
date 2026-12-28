# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A reset link ends when the address of the account changes, even once the former address is back."""
import datetime
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from chardata import login_view, rate_limit
from chardata.account_deletion_fixtures import ADDRESS, a_password_account
from chardata.manage_account_view import _email_change_token
from chardata.models import RateCounter


class AResetLinkEndsAtTheNextAddressChangeTests(TestCase):

    def setUp(self):
        self.user = a_password_account()

    def reset_link(self, minutes_ago=0):
        moment = timezone.now().timestamp() - 60 * minutes_ago
        with mock.patch('django.core.signing.time.time', return_value=moment):
            token = login_view._generate_token_for_password_reset(
                self.user.username, self.user.password, self.user.email)
        return reverse('recover_password', args=(self.user.username, token))

    def move_to(self, address):
        self.client.post(reverse('confirm_email_change', args=(_email_change_token(self.user, address),)))
        self.user.refresh_from_db()
        self.assertEqual(address, self.user.email)

    def age_the_counters(self, days):
        RateCounter.objects.update(window_start=timezone.now() - datetime.timedelta(days=days))

    def test_a_link_from_before_a_change_and_its_return_is_refused(self):
        link = self.reset_link(minutes_ago=5)
        self.assertEqual(200, self.client.get(link).status_code)
        self.move_to('elsewhere@test.local')
        self.move_to(ADDRESS)
        self.assertEqual(403, self.client.get(link).status_code)

    def test_a_link_asked_after_the_change_opens(self):
        self.move_to('elsewhere@test.local')
        RateCounter.objects.update(window_start=timezone.now() - datetime.timedelta(minutes=2))
        self.assertEqual(200, self.client.get(self.reset_link()).status_code)

    def test_the_change_is_remembered_as_long_as_a_link_lasts(self):
        self.move_to('elsewhere@test.local')
        change = RateCounter.objects.filter(key__startswith=rate_limit.ADDRESS_CHANGED)
        rate_limit.note_hit('other', 60)
        for days, kept in ((2, 1), (4, 0)):
            self.age_the_counters(days)
            with self.captureOnCommitCallbacks(execute=True):
                rate_limit.note_hit('visit %d' % days, 60)
            self.assertEqual(kept, change.count(), days)
            self.assertFalse(RateCounter.objects.filter(key='other').exists())
