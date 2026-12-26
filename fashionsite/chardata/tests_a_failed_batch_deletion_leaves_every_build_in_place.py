import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.just_deleted import SESSION_KEY
from chardata.models import Char
from chardata.tests_a_get_on_a_route_that_writes_is_refused import _a_build


class FailedBatchDeletionTests(TestCase):

    def setUp(self):
        owner = User.objects.create_user('collector')
        self.client.force_login(owner)
        self.first = _a_build(owner, name='First')
        self.second = _a_build(owner, name='Second')

    def delete(self, *ids):
        return self.client.post('/deleteprojects/', {'projects': json.dumps(ids)})

    def test_a_stale_second_id_stops_the_batch_before_the_first_save(self):
        Char.objects.filter(pk=self.second.pk).update(deleted=True)
        with mock.patch.object(Char, 'save', autospec=True, side_effect=Char.save) as save:
            answer = self.delete(self.first.pk, self.second.pk)
        self.assertEqual(403, answer.status_code)
        save.assert_not_called()
        self.first.refresh_from_db()
        self.assertFalse(self.first.deleted)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_a_fraction_or_boolean_is_not_a_build_id(self):
        for value in (self.first.pk + 0.9, float(self.first.pk), True, False):
            with self.subTest(value=value):
                self.assertEqual(404, self.delete(value).status_code)
                self.first.refresh_from_db()
                self.assertFalse(self.first.deleted)

    def test_a_failed_second_save_rolls_back_the_first(self):
        save = Char.save

        def fail_on_second(char, **fields):
            if char.pk == self.second.pk:
                raise RuntimeError('second save')
            save(char, **fields)

        with mock.patch.object(Char, 'save', fail_on_second):
            with self.assertRaisesMessage(RuntimeError, 'second save'):
                self.delete(self.first.pk, self.second.pk)
        self.first.refresh_from_db()
        self.assertFalse(self.first.deleted)
