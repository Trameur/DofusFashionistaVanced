import json
import re
from unittest import mock

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata import projects_view
from chardata.account_deletion_fixtures import a_build
from chardata.just_deleted import SESSION_KEY


class UndoFormTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('keeper')
        self.client.force_login(self.owner)
        self.first = a_build(self.owner, 'First')
        self.second = a_build(self.owner, 'Second', shared=True)

    def delete(self, client, *builds):
        response = client.post('/deleteprojects/', {'projects': json.dumps([b.pk for b in builds])})
        self.assertEqual(b'ok', response.content)
        return self.form(client.get('/loadprojects/'))

    def form(self, page):
        form = page.content.decode().split('id="undo-delete"', 1)[1].split('</form>', 1)[0]
        return dict(re.findall(r'name="(batch)"[^>]* value="([^"]+)"', form))

    def assert_deleted(self, first, second):
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.assertEqual((first, second), (self.first.deleted, self.second.deleted))
        self.assertTrue(self.second.link_shared)

    def test_an_older_form_neither_restores_nor_consumes_the_newer_deletion(self):
        old = self.delete(self.client, self.first)
        current = self.delete(self.client, self.second)
        page = self.client.post('/restoreprojects/', old, follow=True)
        self.assert_deleted(True, True)
        self.assertContains(page, 'Nothing to undo')
        self.client.post('/restoreprojects/', current)
        self.assert_deleted(True, False)

    def test_a_form_without_a_batch_cannot_restore_the_current_deletion(self):
        current = self.delete(self.client, self.second)
        page = self.client.post('/restoreprojects/', follow=True)
        self.assert_deleted(False, True)
        self.assertContains(page, 'Nothing to undo')
        self.client.post('/restoreprojects/', current)
        self.assert_deleted(False, False)

    def test_an_older_session_gets_a_usable_form_only_after_reloading(self):
        self.delete(self.client, self.second)
        session = self.client.session
        kept = session[SESSION_KEY]
        session[SESSION_KEY] = {'ids': kept['ids'], 'at': kept['at']}
        session.save()
        page = self.client.post('/restoreprojects/', follow=True)
        self.assert_deleted(False, True)
        self.assertContains(page, 'Nothing to undo')
        self.assertEqual(kept['at'], self.client.session[SESSION_KEY]['at'])
        self.client.post('/restoreprojects/', self.form(page))
        self.assert_deleted(False, False)

    def test_deleting_the_same_build_again_needs_a_new_form(self):
        old = self.delete(self.client, self.second)
        self.client.post('/restoreprojects/', old)
        self.assert_deleted(False, False)
        current = self.delete(self.client, self.second)
        self.client.post('/restoreprojects/', old)
        self.assert_deleted(False, True)
        self.client.post('/restoreprojects/', current)
        self.assert_deleted(False, False)

    def test_finishing_a_partial_undo_cannot_restore_a_fresh_deletion_elsewhere(self):
        form = self.delete(self.client, self.first, self.second)
        with mock.patch.object(projects_view, 'project_cap_reached', side_effect=[False, True]):
            self.client.post('/restoreprojects/', form)
        self.assert_deleted(False, True)
        other = Client()
        other.force_login(self.owner)
        self.delete(other, self.first)
        self.client.post('/restoreprojects/', form)
        self.assert_deleted(True, False)
