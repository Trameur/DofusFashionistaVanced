from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase

from chardata import manage_account_view
from chardata.account_deletion_fixtures import a_build, a_password_account, outcome_of
from chardata.tests_deleting_an_account_asks_for_proof_first import manage_account_view_url


class FinalDeletionTests(TestCase):

    def setUp(self):
        self.user = a_password_account()
        self.build = a_build(self.user, shared=True)
        self.client.force_login(self.user)

    def refused_after(self, change, reason):
        link = manage_account_view_url(self.user)
        destroy = manage_account_view.destroy_account

        def before_lock(*args, **kwargs):
            change()
            return destroy(*args, **kwargs)

        with mock.patch.object(manage_account_view, 'destroy_account', side_effect=before_lock):
            response = self.client.post(link, {'understood': '1'})
        self.assertEqual(reason, outcome_of(response))
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.build.refresh_from_db()
        self.assertEqual((self.user.pk, False, True),
                         (self.build.owner_id, self.build.deleted, self.build.link_shared))
        self.assertEqual([], mail.outbox)

    def test_a_password_reset_invalidates_the_proof(self):
        def reset():
            self.user.set_password('another-password')
            self.user.save(update_fields=['password'])

        self.refused_after(reset, 'invalid')

    def test_a_new_address_invalidates_the_proof_even_with_a_hold(self):
        def change():
            User.objects.filter(pk=self.user.pk).update(email='moved@test.local')
            manage_account_view._start_deletion_hold(self.user)

        self.refused_after(change, 'invalid')

    def test_a_hold_still_applies_with_the_original_address(self):
        self.refused_after(lambda: manage_account_view._start_deletion_hold(self.user), 'too_soon')
