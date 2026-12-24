# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An account at its cap of builds makes no copy, of its own builds nor of a shared one."""
import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.tests_a_copy_starts_as_a_new_build import _a_build

REFUSED = '/loadprojectserror/too_many/'


class ACopyAtTheCapTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('copyfull', 'copyfull@example.test', 'pw')
        self.other = User.objects.create_user('copyother', 'copyother@example.test', 'pw')
        self.client.force_login(self.user)
        self.mine = _a_build(self.user, auto_publish=False, shared=False)
        self.shared = _a_build(self.other, auto_publish=True, shared=True)

    def copies(self):
        """Every way to copy a build within its version, as (path, fields)."""
        return (('/duplicatemyproject/%d/' % self.mine.pk, {}),
                ('/duplicateproject/', {'project_id': json.dumps(self.mine.pk)}),
                ('/duplicatesomeonesproject/%s/' % encode_char_id(self.shared.pk), {}))

    def held(self):
        return Char.objects.filter(owner=self.user).count()

    def test_each_copy_is_made_below_the_cap_and_refused_at_it(self):
        for path, fields in self.copies():
            with self.subTest(path=path):
                Char.objects.filter(owner=self.user).exclude(pk=self.mine.pk).delete()
                with mock.patch('chardata.create_project_view.MAXIMUM_NUMBER_OF_PROJECTS', 2):
                    self.client.post(path, fields)
                    self.assertEqual(2, self.held())
                    answer = self.client.post(path, fields)
                self.assertEqual(2, self.held())
                self.assertIn(REFUSED if answer.status_code == 302 else 'too_many',
                              answer.get('Location') or answer.content.decode())
