# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Of two uses of a reset link at once, one sets the password."""
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from chardata import login_view
from chardata.account_deletion_fixtures import a_password_account


class AResetLinkSetsOnePasswordTests(TestCase):

    def setUp(self):
        self.user = a_password_account()
        self.link = reverse('recover_password', args=(
            self.user.username, login_view._generate_token_for_password_reset(
                self.user.username, self.user.password, self.user.email)))
        self.typed = {'new_password': 'pw-43-solid', 'confirm_password': 'pw-43-solid'}

    def test_the_first_password_set_is_kept(self):
        way_back = login_view._with_way_back

        def while_the_form_is_read(*args):
            self.user.set_password('set-meanwhile')
            self.user.save()
            return way_back(*args)

        with mock.patch.object(login_view, '_with_way_back', side_effect=while_the_form_is_read):
            answer = self.client.post(self.link, self.typed)
        self.assertEqual(403, answer.status_code)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('set-meanwhile'))

    def test_a_lone_use_sets_it_once(self):
        self.assertEqual(200, self.client.post(self.link, self.typed).status_code)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(login_view._prehash_password('pw-43-solid')))
        self.assertEqual(403, self.client.post(self.link, self.typed).status_code)
