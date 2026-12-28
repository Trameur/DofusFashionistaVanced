# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Signing in gives an account the builds its visitor made just before, and no build of anyone else."""
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from chardata.account_deletion_fixtures import PASSWORD, a_build, a_password_account
from chardata.login_view import _prehash_password
from chardata.models import Char


class SigningInClaimsTheGuestsBuildsTests(TestCase):

    def setUp(self):
        self.player = a_password_account()
        self.stored = a_build(self.player, 'Stored')
        self.made = [self.create(''), self.create('/retro')]

    def create(self, prefix):
        known = set(Char.objects.values_list('pk', flat=True))
        self.client.post(prefix + '/createproject/', {
            'project': 'Guest', 'charname': 'Moi', 'level': '60', 'class': 'Iop', 'byhand': 'x'})
        return Char.objects.exclude(pk__in=known).get()

    def owned(self, user):
        return set(Char.objects.filter(owner=user).values_list('pk', flat=True))

    def test_the_password_login_alone_is_enough(self):
        self.client.post(reverse('local_login'), {
            'username': self.player.username, 'password': _prehash_password(PASSWORD)})
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual({self.stored.pk, *(char.pk for char in self.made)}, self.owned(self.player))
        self.assertNotIn('char_ids', self.client.session)

    def test_the_build_opens_right_after_signing_in(self):
        self.client.force_login(self.player)
        self.assertEqual(200, self.client.get('/project/%d/' % self.made[0].pk).status_code)

    def test_a_build_with_an_owner_keeps_it(self):
        other = a_password_account('other', 'other@test.local')
        Char.objects.filter(pk=self.made[0].pk).update(owner=other)
        self.client.force_login(self.player)
        self.client.post('/saveprojecttouser/')
        self.assertEqual({self.made[0].pk}, self.owned(other))
        self.assertEqual({self.stored.pk, self.made[1].pk}, self.owned(self.player))

    def test_the_builds_of_the_account_do_not_change(self):
        before = Char.objects.filter(pk=self.stored.pk).values().get()
        self.client.force_login(self.player)
        self.assertEqual(before, Char.objects.filter(pk=self.stored.pk).values().get())

    def test_a_guest_without_a_build_signs_in_as_before(self):
        visitor = self.client_class()
        visitor.force_login(self.player)
        self.assertEqual({self.stored.pk}, self.owned(self.player))
        self.assertEqual(200, visitor.get('/loadprojects/').status_code)

    def test_a_failed_claim_leaves_the_login_and_a_second_chance(self):
        with mock.patch('chardata.just_deleted.claim_deleted', side_effect=RuntimeError):
            with self.assertLogs('chardata.models', 'WARNING'):
                self.client.force_login(self.player)
        self.assertEqual({self.stored.pk}, self.owned(self.player))
        self.client.post('/saveprojecttouser/')
        self.assertEqual({self.stored.pk, *(char.pk for char in self.made)}, self.owned(self.player))
