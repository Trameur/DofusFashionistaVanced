"""A second press on an undo form lands on the build list, as the first one did, while its builds are back."""
import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import just_deleted
from chardata.account_deletion_fixtures import a_build
from chardata.models import Char
from chardata.tests_a_deleted_build_can_be_brought_back import undo_form

BACK = '/loadprojects/'
NOTHING = '/loadprojectserror/nothing_to_undo/'


class UndoPressedTwiceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('keeper')
        self.client.force_login(self.owner)
        self.builds = [a_build(self.owner, 'First'), a_build(self.owner, 'Second')]

    def delete(self, *builds):
        answer = self.client.post('/deleteprojects/', {'projects': json.dumps([b.pk for b in builds])})
        self.assertEqual(b'ok', answer.content)
        return undo_form(self.client)

    def press(self, form):
        return self.client.post('/restoreprojects/', form)['Location']

    def session_read_before_the_first_press(self, form):
        session = self.client.session
        kept = session[just_deleted.SESSION_KEY]
        self.assertEqual(BACK, self.press(form))
        session = self.client.session
        session.pop(just_deleted.RESTORED_KEY, None)
        session[just_deleted.SESSION_KEY] = kept
        session.save()

    def test_a_press_that_reads_the_session_the_first_one_left(self):
        form = self.delete(*self.builds)
        self.assertEqual([BACK, BACK], [self.press(form), self.press(form)])
        self.assertEqual(2, Char.objects.filter(owner=self.owner, deleted=False).count())

    def test_a_press_that_read_the_session_before_the_first_one_ended(self):
        form = self.delete(*self.builds)
        self.session_read_before_the_first_press(form)
        self.assertEqual(BACK, self.press(form))

    def test_a_build_deleted_again_is_never_said_to_be_back(self):
        form = self.delete(*self.builds)
        self.press(form)
        self.delete(self.builds[1])
        self.assertEqual(NOTHING, self.press(form))
        self.builds[1].refresh_from_db()
        self.assertTrue(self.builds[1].deleted)

    def test_a_build_gone_for_good_is_never_said_to_be_back(self):
        form = self.delete(self.builds[0])
        self.press(form)
        Char.objects.filter(pk=self.builds[0].pk).delete()
        self.assertEqual(NOTHING, self.press(form))

    def test_a_press_long_after_the_first_has_nothing_to_undo(self):
        form = self.delete(*self.builds)
        self.press(form)
        late = just_deleted.time.time() + just_deleted.UNDO_WINDOW + 1
        with mock.patch.object(just_deleted.time, 'time', return_value=late):
            self.assertEqual(NOTHING, self.press(form))

    def test_another_form_has_nothing_to_undo(self):
        self.press(self.delete(*self.builds))
        self.assertEqual(NOTHING, self.press({'batch': 'unknown'}))
        self.assertEqual(NOTHING, self.press({}))

    def test_a_guest_pressing_twice_gets_the_list_twice(self):
        self.client.logout()
        self.client.post('/import/text/', {'text': 'Gelano', 'confirm': '1', 'char_class': 'Cra', 'level': '200'})
        form = self.delete(Char.objects.get(owner=None))
        self.assertEqual([BACK, BACK], [self.press(form), self.press(form)])
