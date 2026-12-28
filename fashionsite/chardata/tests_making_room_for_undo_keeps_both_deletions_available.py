import json
from unittest import mock

from django.test import Client, TestCase

from chardata import just_deleted
from chardata.account_deletion_fixtures import a_build, a_password_account
from chardata.models import Char
from chardata.tests_a_deleted_build_can_be_brought_back import undo_form


class MakingRoomTests(TestCase):

    def delete(self, *builds):
        answer = self.client.post('/deleteprojects/', {'projects': json.dumps([b.pk for b in builds])})
        self.assertEqual(b'ok', answer.content)
        return undo_form(self.client)

    def setUp(self):
        self.owner = a_password_account()
        self.client.force_login(self.owner)
        self.first = a_build(self.owner, 'First')
        self.second = a_build(self.owner, 'Second')
        self.original = self.delete(self.first, self.second)
        self.third = a_build(self.owner, 'Third')
        with mock.patch('chardata.create_project_view.MAXIMUM_NUMBER_OF_PROJECTS', 2):
            self.assertRedirects(self.client.post('/restoreprojects/', self.original),
                                 '/loadprojectserror/too_many/', fetch_redirect_response=False)
        self.assert_deleted(self.second)

    def assert_deleted(self, *builds):
        self.assertEqual({b.pk for b in builds},
                         set(Char.objects.filter(deleted=True, owner=self.owner).values_list('pk', flat=True)))

    def test_both_forms_work_and_the_old_one_never_targets_the_next_deletion(self):
        newer = self.delete(self.third)
        page = self.client.get('/loadprojects/')
        for form in (self.original, newer):
            self.assertContains(page, 'value="%s"' % form['batch'], count=1)
        self.assertContains(page, 'Deleted: Second')
        self.assertContains(page, 'Deleted: Third')
        with mock.patch('chardata.create_project_view.MAXIMUM_NUMBER_OF_PROJECTS', 2):
            self.client.post('/restoreprojects/', self.original)
            self.assert_deleted(self.third)
            latest = self.delete(self.second)
            self.client.post('/restoreprojects/', self.original)
            self.assert_deleted(self.second, self.third)
            self.client.post('/restoreprojects/', newer)
            self.assert_deleted(self.second)
        self.client.post('/restoreprojects/', latest)
        self.assert_deleted()

    def test_another_session_cannot_use_either_form(self):
        newer = self.delete(self.third)
        for visitor in (self.owner, a_password_account('other', 'other@test.local')):
            other = Client()
            other.force_login(visitor)
            for form in (self.original, newer):
                other.post('/restoreprojects/', form)
        self.assert_deleted(self.second, self.third)
        self.client.post('/restoreprojects/', newer)
        self.assert_deleted(self.second)
        self.client.post('/restoreprojects/', self.original)
        self.assert_deleted()

    def test_later_deletions_replace_each_other(self):
        self.delete(self.third)
        for name in ('Fourth', 'Fifth'):
            self.delete(a_build(self.owner, name))
        page = self.client.get('/loadprojects/')
        for name, count in (('Second', 1), ('Third', 1), ('Fourth', 0), ('Fifth', 1)):
            self.assertContains(page, 'Deleted: ' + name, count=count)

    def test_making_room_does_not_extend_the_remainder(self):
        session = self.client.session
        session[just_deleted.SESSION_KEY]['at'] -= just_deleted.UNDO_WINDOW - 30
        session.save()
        newer = self.delete(self.third)
        self.assertContains(self.client.get('/loadprojects/'), 'Deleted: Second')
        with mock.patch.object(just_deleted.time, 'time', return_value=just_deleted.time.time() + 60):
            self.client.post('/restoreprojects/', self.original)
            self.client.post('/restoreprojects/', newer)
        self.assert_deleted(self.second)
