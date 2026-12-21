# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Only the site flags a supporter: nothing a user posts creates or extends the flag."""
import datetime

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import Supporter, UserAlias


class AUserCannotMakeThemselfASupporterTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('Copperleaf', 'copper@example.test', 'pw-42-solid')
        UserAlias.objects.create(user=self.user, alias='Copperleaf')
        self.client.force_login(self.user)

    def _post_everything(self):
        for data in ({'from_page': '1', 'supporter_badge': '1'},
                     {'supporter': '1', 'show_badge': '1', 'show_on_list': '1',
                      'since': '2020-01-01', 'until': ''},
                     {'supporter_badge': 'true'}):
            self.client.post('/settings/save/', data)
        self.client.post('/settings/swap/', {'key': 'supporter', 'on': 'true'})

    def test_posting_any_status_key_to_the_settings_creates_no_row(self):
        self._post_everything()
        self.assertFalse(Supporter.objects.filter(user=self.user).exists())

    def test_an_expired_supporter_cannot_bring_the_flag_back(self):
        ended = datetime.date(2026, 1, 1)
        Supporter.objects.create(user=self.user, since=datetime.date(2025, 1, 1),
                                 until=ended, show_badge=False)
        self._post_everything()
        row = Supporter.objects.get(user=self.user)
        self.assertEqual(ended, row.until)
        self.assertFalse(row.show_badge)

    def test_the_admin_action_answers_a_plain_user_with_a_404(self):
        answer = self.client.post('/admin-supporter-action/',
                                  {'account': 'Copperleaf', 'action': 'add'})
        self.assertEqual(404, answer.status_code)
        self.assertFalse(Supporter.objects.exists())
