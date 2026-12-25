# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A signed-out visitor holds a build in each version: another version's build, or its deletion, leaves the others open, and signing in claims them all."""
import json

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata.encoded_char_id import encode_char_id
from chardata.models import Char


class AGuestHoldsSeveralBuildsTests(TestCase):

    def setUp(self):
        self.main = self.create('')
        self.retro = self.create('/retro')

    def create(self, prefix):
        known = set(Char.objects.values_list('pk', flat=True))
        self.client.post(prefix + '/createproject/', {
            'project': 'Guest', 'charname': 'Moi', 'level': '60', 'class': 'Iop', 'byhand': 'x'})
        return Char.objects.exclude(pk__in=known).get()

    def opens(self, prefix, char, client=None):
        return (client or self.client).get('%s/project/%d/' % (prefix, char.pk)).status_code

    def test_a_build_of_another_version_leaves_the_first_one_open(self):
        self.assertEqual(('dofus3', 'retro'), (self.main.game_version, self.retro.game_version))
        self.assertEqual(200, self.opens('', self.main))
        self.assertEqual(200, self.opens('/retro', self.retro))
        self.assertEqual(403, self.opens('', self.main, Client()))

    def test_deleting_one_leaves_the_other_open_and_frees_its_version(self):
        self.client.post('/deleteprojects/', {'projects': json.dumps([self.main.pk])})
        self.main.refresh_from_db()
        self.assertTrue(self.main.deleted)
        self.assertEqual(200, self.opens('/retro', self.retro))
        self.assertEqual(403, self.opens('', self.main))
        self.assertEqual({'retro': self.retro.pk}, self.client.session['char_ids'])

    def test_a_build_opens_under_its_own_version_only(self):
        self.assertEqual(404, self.opens('/retro', self.main))
        self.assertEqual(404, self.opens('', self.retro))

    def test_the_copy_of_a_shared_build_opens_for_the_guest_who_made_it(self):
        Char.objects.filter(pk=self.main.pk).update(link_shared=True)
        visitor = Client()
        visitor.post('/duplicatesomeonesproject/%s/' % encode_char_id(self.main.pk))
        copy = Char.objects.order_by('-pk').first()
        self.assertNotIn(copy.pk, (self.main.pk, self.retro.pk))
        self.assertEqual(200, self.opens('', copy, visitor))
        self.assertEqual(403, self.opens('', copy))

    def test_signing_in_claims_every_one_of_them(self):
        user = User.objects.create_user('newcomer', 'newcomer@example.test', 'pw')
        self.client.post('/saveprojecttouser/')
        self.assertEqual(0, Char.objects.exclude(owner=None).count())
        self.client.force_login(user)
        self.client.post('/saveprojecttouser/')
        self.assertEqual({self.main.pk, self.retro.pk},
                         set(Char.objects.filter(owner=user).values_list('pk', flat=True)))

    def test_signing_in_claims_the_others_when_one_is_gone(self):
        user = User.objects.create_user('newcomer', 'newcomer@example.test', 'pw')
        Char.objects.filter(pk=self.main.pk).delete()
        self.client.force_login(user)
        self.assertEqual(200, self.client.post('/saveprojecttouser/').status_code)
        self.assertEqual([self.retro.pk],
                         list(Char.objects.filter(owner=user).values_list('pk', flat=True)))
        self.assertNotIn('char_ids', self.client.session)
