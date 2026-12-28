from unittest import mock

from django.conf import settings
from django.core.signing import TimestampSigner
from django.test import TestCase
from django.utils import timezone

from chardata import login_view, manage_account_view
from chardata.account_deletion_fixtures import a_password_account
from chardata.models import RateCounter


class ResetTimeTests(TestCase):

    def setUp(self):
        self.user = a_password_account()
        self.second = timezone.now().replace(microsecond=0)
        self.details = self.user.username, self.user.password, self.user.email

    def change_at(self, microsecond):
        manage_account_view._start_deletion_hold(self.user)
        RateCounter.objects.filter(key=manage_account_view._deletion_hold_key(self.user)).update(
            window_start=self.second.replace(microsecond=microsecond))

    def test_a_link_after_the_change_works_until_the_next_change_in_that_second(self):
        self.change_at(200000)
        with mock.patch('django.core.signing.time.time', return_value=self.second.timestamp() + 0.6):
            token = login_view._generate_token_for_password_reset(*self.details)
            self.assertTrue(login_view._reset_link_still_holds(self.user, token))
            self.change_at(800000)
            self.assertFalse(login_view._reset_link_still_holds(self.user, token))

    def test_a_link_with_only_whole_seconds_keeps_its_timeout_and_conservative_cutoff(self):
        now = self.second.timestamp()
        with mock.patch('django.core.signing.time.time', return_value=now):
            token = TimestampSigner(salt=login_view.PASSWORD_RESET_SALT).sign(
                login_view._password_reset_hmac(*self.details))
            self.assertTrue(login_view._reset_link_still_holds(self.user, token))
        with mock.patch('django.core.signing.time.time', return_value=now + settings.PASSWORD_RESET_TIMEOUT + 1):
            self.assertFalse(login_view._reset_link_still_holds(self.user, token))
        self.change_at(200000)
        self.assertFalse(login_view._reset_link_still_holds(self.user, token))
