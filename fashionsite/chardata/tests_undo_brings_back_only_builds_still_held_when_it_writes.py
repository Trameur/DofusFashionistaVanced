"""An undo writes only the builds that are still deleted and still belong to whoever presses it."""
import json

from django.contrib.auth.models import User
from django.db import connection
from django.test import TransactionTestCase

from chardata.account_deletion import destroy_account, purge_detached_builds
from chardata.account_deletion_fixtures import a_build
from chardata.anon_projects import SESSION_KEY
from chardata.models import Char
from chardata.tests_a_deleted_build_can_be_brought_back import undo_form

BACK = '/loadprojects/'
NOTHING = '/loadprojectserror/nothing_to_undo/'


class UndoWritesOnlyBuildsStillHeldTests(TransactionTestCase):

    def setUp(self):
        self.owner = User.objects.create_user('keeper')
        self.other = User.objects.create_user('neighbour')
        self.client.force_login(self.owner)
        self.ids = [a_build(self.owner, name, shared=True).pk for name in ('First', 'Second')]

    def delete(self, ids):
        self.assertEqual(b'ok', self.client.post('/deleteprojects/', {'projects': json.dumps(ids)}).content)
        return undo_form(self.client)

    def press(self, form, meanwhile):
        """Where the undo leads when meanwhile() runs between its read of the builds and its first write."""
        done = []

        def execute(run, sql, params, many, context):
            if sql.startswith('UPDATE "chardata_char"') and not done:
                done.append(True)
                meanwhile()
            return run(sql, params, many, context)

        with connection.execute_wrapper(execute):
            answer = self.client.post('/restoreprojects/', form)
        self.assertTrue(done)
        return answer['Location']

    def rows(self, ids=None):
        return list(Char.objects.filter(pk__in=ids or self.ids).order_by('pk').values_list('owner_id', 'deleted'))

    def test_the_account_is_deleted(self):
        removed = []
        place = self.press(self.delete(self.ids), lambda: removed.append(destroy_account(self.owner.pk)))
        self.assertEqual(NOTHING, place)
        self.assertEqual([(None, True), (None, True)], self.rows())
        self.assertEqual(2, purge_detached_builds(removed[0].build_ids))

    def test_a_build_goes_to_another_account(self):
        place = self.press(self.delete(self.ids),
                           lambda: Char.objects.filter(pk=self.ids[1]).update(owner=self.other))
        self.assertEqual(BACK, place)
        self.assertEqual([(self.owner.pk, False), (self.other.pk, True)], self.rows())

    def test_every_build_is_purged(self):
        place = self.press(self.delete(self.ids), Char.objects.filter(pk__in=self.ids).delete)
        self.assertEqual(NOTHING, place)

    def test_another_press_brings_them_back_first(self):
        place = self.press(self.delete(self.ids),
                           lambda: Char.objects.filter(pk__in=self.ids).update(deleted=False))
        self.assertEqual(BACK, place)
        self.assertEqual([(self.owner.pk, False)] * 2, self.rows())

    def test_a_guest_whose_build_joins_an_account_from_another_tab(self):
        self.client.logout()
        self.client.post('/import/text/', {'text': 'Gelano', 'confirm': '1', 'char_class': 'Cra', 'level': '200'})
        build = Char.objects.get(owner=None)
        place = self.press(self.delete([build.pk]),
                           lambda: Char.objects.filter(pk=build.pk).update(owner=self.other))
        self.assertEqual(NOTHING, place)
        self.assertEqual([(self.other.pk, True)], self.rows([build.pk]))
        self.assertNotIn(SESSION_KEY, self.client.session)
