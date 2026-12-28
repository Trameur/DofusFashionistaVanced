import json

from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from django.test import TestCase

from chardata.account_deletion import destroy_account
from chardata.account_deletion_fixtures import PASSWORD, a_build, a_password_account
from chardata.just_deleted import SESSION_KEY as DELETED_BUILDS
from chardata.login_view import _prehash_password
from chardata.models import Char


class GuestAfterDeletionTests(TestCase):

    def create(self, prefix=''):
        self.client.post(prefix + '/createproject/', {
            'project': 'Guest', 'charname': 'Oak', 'level': '60', 'class': 'Iop', 'byhand': 'x'})
        return Char.objects.get(owner=None, deleted=False, game_version='retro' if prefix else 'dofus3')

    def test_a_guest_build_goes_to_the_next_login_and_a_detached_build_does_not(self):
        previous = a_password_account()
        next_user = a_password_account('next', 'next@test.local')
        self.client.force_login(previous)
        old = a_build(previous)
        self.client.post('/deleteprojects/', {'projects': json.dumps([old.pk])})
        self.assertIn(DELETED_BUILDS, self.client.session)
        destroy_account(previous.pk)
        guest = self.create()
        for key in (SESSION_KEY, BACKEND_SESSION_KEY, HASH_SESSION_KEY, DELETED_BUILDS):
            self.assertNotIn(key, self.client.session)
        self.assertEqual(b'ok', self.client.post('/local_login/', {
            'username': next_user.username, 'password': _prehash_password(PASSWORD)}).content)
        guest.refresh_from_db()
        old.refresh_from_db()
        self.assertEqual(next_user, guest.owner)
        self.assertIsNone(old.owner)
        self.assertTrue(old.deleted)

    def test_a_build_of_a_deleted_account_cannot_be_brought_back(self):
        previous = a_password_account()
        self.client.force_login(previous)
        old = a_build(previous)
        self.client.post('/deleteprojects/', {'projects': json.dumps([old.pk])})
        batch = self.client.session[DELETED_BUILDS]['batch']
        destroy_account(previous.pk)
        self.client.post('/restoreprojects/', {'batch': batch})
        old.refresh_from_db()
        self.assertTrue(old.deleted)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_reading_with_an_old_session_costs_no_more_and_leaves_it_alone(self):
        previous = a_password_account()
        self.client.force_login(previous)
        destroy_account(previous.pk)
        with self.assertNumQueries(0):
            answer = self.client.get('/jsi18n/', headers={'accept': 'text/html'})
        self.assertNotIn('Cookie', answer['Vary'])
        self.client.get('/about/', headers={'accept': 'text/html'})
        self.assertIn(SESSION_KEY, self.client.session)

    def test_a_visitor_keeps_the_same_session_and_the_first_build(self):
        first = self.create()
        session = self.client.session
        session['language'] = 'fr'
        session.save()
        second = self.create('/retro')
        self.assertEqual(session.session_key, self.client.session.session_key)
        self.assertEqual('fr', self.client.session['language'])
        self.assertEqual({'dofus3': first.pk, 'retro': second.pk}, self.client.session['char_ids'])
