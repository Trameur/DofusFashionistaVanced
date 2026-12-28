# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""For ten minutes the build list offers to bring back what was just deleted, to the one who deleted it only."""
import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata import just_deleted, projects_view
from chardata.models import Char

UNDO = 'id="undo-delete"'


def undo_form(client):
    return {'batch': client.session[just_deleted.SESSION_KEY]['batch']}


class ADeletedBuildCanBeBroughtBackTests(TestCase):

    def setUp(self):
        self.player = User.objects.create_user('player', 'player@test.local', 'pw-42-solid')
        self.client.force_login(self.player)

    def build(self, name, owner):
        return Char.objects.create(name=name, char_name=name, level=200, char_class='Cra', owner=owner,
                                   link_shared=True, game_version='dofus3', stats_weight=b'', minimum_stats=b'')

    def delete(self, client, *chars):
        answer = client.post('/deleteprojects/', {'projects': json.dumps([char.pk for char in chars])})
        self.assertEqual(b'ok', answer.content)

    def test_the_builds_come_back_as_they_were(self):
        first, second = self.build('Firstbuild', self.player), self.build('Secondbuild', self.player)
        self.assertNotContains(self.client.get('/loadprojects/'), UNDO)
        self.delete(self.client, first, second)
        page = self.client.get('/fr/loadprojects/')
        self.assertContains(page, UNDO)
        self.assertContains(page, 'Supprimé : Firstbuild, Secondbuild')
        self.assertRedirects(self.client.post('/restoreprojects/', undo_form(self.client)),
                             '/loadprojects/', fetch_redirect_response=False)
        self.assertEqual(2, Char.objects.filter(deleted=False, link_shared=True, owner=self.player).count())
        self.assertNotContains(self.client.get('/loadprojects/'), UNDO)

    def test_the_page_comes_back_at_its_top_where_the_offer_stands(self):
        self.build('Firstbuild', self.player)
        script = self.client.get('/loadprojects/').content.decode()
        deletion = script[script.index('function deleteProj()'):script.index('function duplicateProj()')]
        self.assertRegex(deletion, r"history\.scrollRestoration = 'manual';\s*location\.reload\(\);")

    def test_the_offer_ends(self):
        char = self.build('Firstbuild', self.player)
        self.delete(self.client, char)
        late = just_deleted.time.time() + just_deleted.UNDO_WINDOW + 1
        with mock.patch.object(just_deleted.time, 'time', return_value=late):
            self.assertNotContains(self.client.get('/loadprojects/'), UNDO)
            self.client.post('/restoreprojects/', undo_form(self.client))
        char.refresh_from_db()
        self.assertTrue(char.deleted)

    def test_nobody_else_brings_it_back(self):
        char = self.build('Firstbuild', self.player)
        self.delete(self.client, char)
        other = Client()
        other.force_login(User.objects.create_user('other', 'other@test.local', 'pw-42-solid'))
        for stranger in (Client(), other):
            stranger.post('/restoreprojects/', undo_form(self.client))
            char.refresh_from_db()
            self.assertTrue(char.deleted)

    def test_an_account_at_its_cap_is_told_so(self):
        char = self.build('Firstbuild', self.player)
        self.delete(self.client, char)
        with mock.patch.object(projects_view, 'project_cap_reached', return_value=True):
            self.assertRedirects(self.client.post('/restoreprojects/', undo_form(self.client)),
                                 '/loadprojectserror/too_many/', fetch_redirect_response=False)
        char.refresh_from_db()
        self.assertTrue(char.deleted)

    def test_a_guest_who_signs_in_can_still_undo(self):
        guest = Client()
        for version in ('', '/beta'):
            guest.post(version + '/import/text/',
                       {'text': 'Gelano', 'confirm': '1', 'char_class': 'Cra', 'level': '200'})
        chars = list(Char.objects.filter(owner=None).order_by('pk'))
        self.assertEqual(['dofus3', 'beta'], [char.game_version for char in chars])
        guest.post('/beta/deleteprojects/', {'projects': json.dumps([chars[1].pk])})
        strangers = self.build('Notmine', None)
        Char.objects.filter(pk=strangers.pk).update(deleted=True)
        guest.force_login(self.player)
        guest.post('/saveprojecttouser/')
        self.assertContains(guest.get('/beta/loadprojects/'), UNDO)
        guest.post('/beta/restoreprojects/', undo_form(guest))
        for char, owner, deleted in ((chars[0], self.player, False), (chars[1], self.player, False),
                                     (strangers, None, True)):
            char.refresh_from_db()
            self.assertEqual((owner, deleted), (char.owner, char.deleted))

    def test_a_guest_who_signs_in_too_late_claims_nothing(self):
        guest = Client()
        guest.post('/import/text/', {'text': 'Gelano', 'confirm': '1', 'char_class': 'Cra', 'level': '200'})
        char = Char.objects.get(owner=None)
        self.delete(guest, char)
        late = just_deleted.time.time() + just_deleted.UNDO_WINDOW + 1
        with mock.patch.object(just_deleted.time, 'time', return_value=late):
            guest.force_login(self.player)
            guest.post('/saveprojecttouser/')
        char.refresh_from_db()
        self.assertIsNone(char.owner)

    def test_the_rest_of_a_batch_can_still_be_undone_once_there_is_room(self):
        first, second = self.build('Firstbuild', self.player), self.build('Secondbuild', self.player)
        self.delete(self.client, first, second)
        with mock.patch.object(projects_view, 'project_cap_reached', side_effect=[False, True]):
            self.assertRedirects(self.client.post('/restoreprojects/', undo_form(self.client)),
                                 '/loadprojectserror/too_many/', fetch_redirect_response=False)
        page = self.client.get('/loadprojects/')
        self.assertContains(page, UNDO)
        self.client.post('/restoreprojects/', undo_form(self.client))
        self.assertEqual(2, Char.objects.filter(deleted=False, owner=self.player).count())

    def test_a_guest_finds_the_build_again_unless_another_took_its_place(self):
        guest = Client()
        guest.post('/import/text/', {'text': 'Gelano', 'confirm': '1', 'char_class': 'Cra', 'level': '200'})
        char = Char.objects.get(owner=None)
        self.delete(guest, char)
        self.assertContains(guest.get('/loadprojects/'), UNDO)
        guest.post('/restoreprojects/', undo_form(guest))
        self.assertEqual(200, guest.get('/solution/%d/' % char.pk).status_code)
        self.delete(guest, char)
        guest.post('/import/text/', {'text': 'Gelano', 'confirm': '1', 'char_class': 'Cra', 'level': '200'})
        self.assertNotContains(guest.get('/loadprojects/'), UNDO)
