"""A request still running when its account is deleted answers as one whose session has ended.

The error of the production database is raised by hand: the test database words it otherwise.
"""
from unittest import mock

from django.contrib.auth.models import User
from django.db import IntegrityError
from django.test import TestCase

from chardata.account_deletion_fixtures import a_build
from chardata.models import BuildComment, BuildVote

SCRIPT = {'X-Requested-With': 'XMLHttpRequest'}
NO_SUCH_PARENT = 1452
DUPLICATE = 1062


class AccountDeletedMeanwhileTests(TestCase):

    def setUp(self):
        self.build = a_build(User.objects.create_user('author'), shared=True)
        self.leaver = User.objects.create_user('leaver')
        self.client.force_login(self.leaver)

    def refusing(self, model, method, code, deleted=True):
        def refuse(*args, **kwargs):
            if deleted:
                User.objects.filter(pk=self.leaver.pk).delete()
            raise IntegrityError(code, 'refused')
        return mock.patch.object(model.objects, method, side_effect=refuse)

    def comment(self, **options):
        return self.client.post('/postcomment/%d/' % self.build.pk, {'content': 'Good one'}, **options)

    def vote(self):
        return self.client.post('/votebuild/%d/' % self.build.pk,
                                {'vote_type': 'like', 'action': 'add'}, headers=SCRIPT)

    def test_a_script_is_told_its_session_has_ended(self):
        with self.refusing(BuildComment, 'create', NO_SUCH_PARENT):
            answer = self.comment(headers=SCRIPT)
        self.assertEqual(401, answer.status_code)
        self.assertFalse(answer.json()['ok'])

    def test_a_reader_goes_to_the_login_page(self):
        with self.refusing(BuildComment, 'create', NO_SUCH_PARENT):
            answer = self.comment()
        self.assertRedirects(answer, '/login/', fetch_redirect_response=False)

    def test_a_vote_answers_the_same(self):
        with self.refusing(BuildVote, 'get_or_create', NO_SUCH_PARENT):
            self.assertEqual(401, self.vote().status_code)

    def test_stock_saved_by_a_missing_account_answers_the_same(self):
        User.objects.filter(pk=self.leaver.pk).delete()
        with mock.patch('django.contrib.auth.get_user', return_value=self.leaver):
            answer = self.client.post(
                '/workshop/stock/', {'updates': [{'ingredient_ankama_id': 5, 'subtype': 'resources', 'owned': 3}]},
                content_type='application/json', headers=SCRIPT)
        self.assertEqual(401, answer.status_code)

    def test_the_same_error_with_the_account_still_there_stays_an_error(self):
        with self.refusing(BuildComment, 'create', NO_SUCH_PARENT, deleted=False):
            with self.assertRaises(IntegrityError):
                self.comment(headers=SCRIPT)
        with self.refusing(BuildVote, 'get_or_create', NO_SUCH_PARENT, deleted=False):
            with self.assertLogs('chardata.shared_builds_view', 'ERROR'):
                self.assertEqual(500, self.vote().status_code)

    def test_another_error_of_a_deleted_account_stays_an_error(self):
        with self.refusing(BuildComment, 'create', DUPLICATE):
            with self.assertRaises(IntegrityError):
                self.comment(headers=SCRIPT)
