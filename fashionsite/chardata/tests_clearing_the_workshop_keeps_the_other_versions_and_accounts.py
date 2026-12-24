# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""POST workshop/clear/ removes the caller's cards of the version it is on, and no other card."""
from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import WorkshopItem


class ClearingTheWorkshopTests(TestCase):

    def test_only_the_callers_cards_of_that_version_go(self):
        user = User.objects.create_user('clearer', 'clearer@example.test', 'pw')
        other = User.objects.create_user('bystander', 'bystander@example.test', 'pw')
        for owner in (user, other):
            for version in ('dofus3', 'retro'):
                WorkshopItem.objects.create(user=owner, item_id=1, game_version=version)
        self.client.force_login(user)
        for path, kept in (('/workshop/clear/', {(user.pk, 'retro')}), ('/retro/workshop/clear/', set())):
            with self.subTest(path=path):
                self.assertEqual(1, self.client.post(path).json()['removed_count'])
                self.assertEqual(kept | {(other.pk, 'dofus3'), (other.pk, 'retro')}, set(
                    WorkshopItem.objects.values_list('user_id', 'game_version')))
