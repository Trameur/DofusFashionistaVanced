# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build list deletes and duplicates the builds of the signed-in account only, shared or not."""
import json

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import Char
from chardata.tests_a_copy_starts_as_a_new_build import _a_build


class SomeoneElsesBuildTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('listowner', 'listowner@example.test', 'pw')
        self.stranger = User.objects.create_user('listother', 'listother@example.test', 'pw')
        self.char = _a_build(self.owner, auto_publish=True, shared=True)

    def test_a_stranger_deletes_nothing(self):
        for user in (self.stranger, None):
            with self.subTest(user=user):
                self.client.logout()
                if user is not None:
                    self.client.force_login(user)
                answer = self.client.post('/deleteprojects/',
                                          {'projects': json.dumps([self.char.pk])})
                self.assertEqual(403, answer.status_code)
                self.char.refresh_from_db()
                self.assertFalse(self.char.deleted)

    def test_a_stranger_duplicates_nothing_from_the_list_nor_by_address(self):
        self.client.force_login(self.stranger)
        for path, fields in (('/duplicateproject/', {'project_id': json.dumps(self.char.pk)}),
                             ('/duplicatemyproject/%d/' % self.char.pk, {})):
            with self.subTest(path=path):
                self.assertEqual(403, self.client.post(path, fields).status_code)
        self.assertEqual(1, Char.objects.count())

    def test_the_owner_deletes_it_and_it_no_longer_opens_nor_copies(self):
        self.client.force_login(self.owner)
        self.assertEqual(200, self.client.get('/infeasible/%d/' % self.char.pk).status_code)
        self.client.post('/deleteprojects/', {'projects': json.dumps([self.char.pk])})
        self.char.refresh_from_db()
        self.assertTrue(self.char.deleted)
        self.assertEqual(403, self.client.get('/infeasible/%d/' % self.char.pk).status_code)
        self.assertEqual(403, self.client.post(
            '/duplicatemyproject/%d/' % self.char.pk).status_code)
        self.assertEqual(1, Char.objects.count())
