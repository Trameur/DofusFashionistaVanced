"""A write or a poll whose account is deleted just before one of its statements answers as an ended session."""
import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.db import IntegrityError, connection
from django.test import TransactionTestCase
from django.utils import timezone

from chardata.account_deletion_fixtures import a_build
from chardata.just_deleted import SESSION_KEY
from chardata.models import BuildTag, Char, LongSearch

SCRIPT = {'X-Requested-With': 'XMLHttpRequest'}
NO_SUCH_PARENT = 1452


class AccountDeletedBeforeAStatementTests(TransactionTestCase):

    def setUp(self):
        self.leaver = User.objects.create_user('leaver', 'leaver@test.local')
        self.build = a_build(self.leaver)
        self.client.force_login(self.leaver)

    def post(self, address, form, before='UPDATE "chardata_char"', remove=None):
        """The answer when remove, by default the account, goes just before the first such statement."""
        rows = remove or User.objects.filter(pk=self.leaver.pk)
        gone = []

        def execute(run, sql, params, many, context):
            if sql.startswith(before) and not gone:
                gone.append(True)
                rows.delete()
            return run(sql, params, many, context)

        with connection.execute_wrapper(execute):
            try:
                return self.client.post(address, form, headers=SCRIPT)
            finally:
                self.assertTrue(gone)

    def test_a_new_build(self):
        answer = self.post('/createproject/', {
            'project': 'N', 'charname': 'x', 'class': 'Cra', 'level': '60', 'where_to_go': 'wizard'})
        self.assertEqual(401, answer.status_code)

    def test_the_points(self):
        self.assertEqual(401, self.post('/save_char/%d/' % self.build.pk, {'vit': '10'}).status_code)

    def test_a_deletion(self):
        with mock.patch('chardata.projects_view.transaction', SimpleNamespace(atomic=nullcontext)):
            answer = self.post('/deleteprojects/', {'projects': json.dumps([self.build.pk])})
        self.assertEqual(401, answer.status_code)

    def test_an_undone_deletion_has_nothing_left_to_undo(self):
        self.client.post('/deleteprojects/', {'projects': json.dumps([self.build.pk])})
        batch = self.client.session[SESSION_KEY]['batch']
        answer = self.post('/restoreprojects/', {'batch': batch})
        self.assertEqual('/loadprojectserror/nothing_to_undo/', answer['Location'])

    def test_the_account_page(self):
        answer = self.post('/saveaccount/', {'alias': 'other', 'email': self.leaver.email,
                                             'email_shown': self.leaver.email},
                           before='UPDATE "chardata_useralias"')
        self.assertEqual(401, answer.status_code)

    def poll(self, removed):
        LongSearch.objects.create(char=self.build, level='high', scale=2, args='{}',
                                  visitor='user:%d' % self.leaver.pk,
                                  created=timezone.now(), seen=timezone.now())
        original = LongSearch.refresh_from_db

        def refresh(job, *args, **kwargs):
            removed.delete()
            return original(job, *args, **kwargs)

        with mock.patch.object(LongSearch, 'refresh_from_db', refresh):
            return self.client.get('/longsearch/%d/state/' % self.build.pk, headers=SCRIPT)

    def test_a_search_poll(self):
        self.assertEqual(401, self.poll(User.objects.filter(pk=self.leaver.pk)).status_code)

    def tag(self, deleted):
        def refuse(*args, **kwargs):
            if deleted:
                User.objects.filter(pk=self.leaver.pk).delete()
            raise IntegrityError(NO_SUCH_PARENT, 'refused')

        with mock.patch.object(BuildTag.objects, 'create', side_effect=refuse):
            return self.client.post('/addtag/%d/' % self.build.pk, {'tag': 'water'}, headers=SCRIPT)

    def test_a_tag_is_not_said_to_be_there_already(self):
        self.assertEqual(401, self.tag(deleted=True).status_code)
        self.assertFalse(BuildTag.objects.exists())

    def test_a_row_missing_from_an_account_still_there_stays_an_error(self):
        with self.assertRaises(Char.NotUpdated):
            self.post('/save_char/%d/' % self.build.pk, {'vit': '10'},
                      remove=Char.objects.filter(pk=self.build.pk))

    def test_a_search_missing_from_an_account_still_there_stays_an_error(self):
        with self.assertRaises(LongSearch.DoesNotExist):
            self.poll(LongSearch.objects.all())

    def test_a_refused_tag_of_an_account_still_there_answers_as_before(self):
        self.assertEqual(400, self.tag(deleted=False).status_code)
