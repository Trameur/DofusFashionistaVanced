# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Reset to the default list button of the Forbid items section: the list a new build of the version gets, for a build the visitor may edit, on a POST only."""
import json
import pickle

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata.anon_projects import SESSION_KEY
from chardata.lock_forbid import (get_all_exclusions_ids, get_default_exclusions,
                                  get_inclusions_dict)
from chardata.models import Char
from fashionistapulp.game_versions import GAME_VERSIONS
from fashionistapulp.structure import get_structure, set_current_game_version


class TheForbidResetTests(TestCase):

    VERSION = 'dofus3'

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(self.VERSION)
        prefix = GAME_VERSIONS[self.VERSION].prefix
        self.prefix = '/' + prefix if prefix else ''
        self.owner = User.objects.create_user('forbidreset', 'fr@test.local', 'pw-forbid-reset-1')
        self.char = self._char(self.owner)
        self.defaults = get_default_exclusions(self.char)
        self.assertGreater(len(self.defaults), 1, 'the version has no default list to reset to')
        all_items = get_structure(self.VERSION).get_all_unique_items_ids_with_type()
        self.extras = [item_id for item_id in sorted(all_items) if item_id not in self.defaults][:3]

    def _char(self, owner, shared=False):
        return Char.objects.create(
            name='Reset', char_name='reset', char_class='Iop', char_build='build',
            level=200, minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            options=b'', inclusions=b'', exclusions=b'', owner=owner,
            link_shared=shared, game_version=self.VERSION)

    def _store(self, item_ids, char=None):
        char = char or self.char
        char.exclusions = pickle.dumps(item_ids)
        char.save()

    def _url(self, char=None):
        return '%s/exclusionsreset/%d/' % (self.prefix, (char or self.char).pk)

    def _reset(self, client=None, char=None):
        return (client or self.client).post(self._url(char))

    def _stored(self, char=None):
        char = char or self.char
        char.refresh_from_db()
        return get_all_exclusions_ids(char)

    def test_the_reset_stores_exactly_the_versions_default_list(self):
        self.client.force_login(self.owner)
        self._store(self.extras + self.defaults[1:])
        answer = self._reset()
        self.assertEqual(200, answer.status_code, answer.content)
        self.assertEqual(self.defaults, self._stored())
        drawn = {entry['id'] for entry in json.loads(answer.content)['forbids']['items']}
        self.assertTrue(drawn, 'the answer draws no forbidden item')
        self.assertFalse(drawn & set(self.extras))

    def test_the_reset_removes_the_items_the_player_forbade(self):
        self.client.force_login(self.owner)
        self._store(self.defaults + self.extras)
        self._reset()
        self.assertFalse(set(self._stored()) & set(self.extras))

    def test_the_reset_forbids_again_the_defaults_the_player_allowed(self):
        self.client.force_login(self.owner)
        self._store([])
        self._reset()
        self.assertEqual(self.defaults, self._stored())

    def test_the_reset_unlocks_a_default_item_and_sends_the_locks_back(self):
        self.client.force_login(self.owner)
        self._store([])
        item = get_structure(self.VERSION).get_item_by_id(self.defaults[0])
        self.char.inclusions = pickle.dumps({'weapon': item.id})
        self.char.save()
        answer = json.loads(self._reset().content)
        self.char.refresh_from_db()
        self.assertNotIn(item.id, get_inclusions_dict(self.char).values())
        self.assertIn('locks', answer)

    def test_an_anonymous_visitor_resets_the_build_his_session_owns(self):
        anon = self._char(None)
        self._store(self.extras, anon)
        session = self.client.session
        session[SESSION_KEY] = {self.VERSION: anon.pk}
        session.save()
        self.assertEqual(200, self._reset(char=anon).status_code)
        self.assertEqual(self.defaults, self._stored(anon))

    def test_a_build_the_visitor_may_not_edit_is_refused_and_left_alone(self):
        stranger = User.objects.create_user('forbidstranger', 'fs@test.local', 'pw-forbid-reset-2')
        shared = self._char(self.owner, shared=True)
        anon = self._char(None)
        for char in (self.char, shared, anon):
            self._store(list(self.extras), char)
        cases = [('signed out', Client(), self.char), ('signed out, shared', Client(), shared),
                 ('signed out, anonymous build', Client(), anon)]
        other = Client()
        other.force_login(stranger)
        cases += [('another player', other, self.char), ('another player, shared', other, shared),
                  ('another player, anonymous build', other, anon)]
        for label, client, char in cases:
            with self.subTest(label):
                self.assertEqual(403, self._reset(client, char).status_code)
                self.assertEqual(self.extras, self._stored(char))

    def test_a_get_is_refused_and_changes_nothing(self):
        self.client.force_login(self.owner)
        self._store(list(self.extras))
        self.assertEqual(405, self.client.get(self._url()).status_code)
        self.assertEqual(self.extras, self._stored())

    def test_a_post_without_the_csrf_token_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self._store(list(self.extras))
        self.assertEqual(403, client.post(self._url()).status_code)
        self.assertEqual(self.extras, self._stored())

    def test_the_build_details_page_draws_the_button_and_its_question(self):
        self.client.force_login(self.owner)
        page = self.client.get('%s/project/%d/' % (self.prefix, self.char.pk))
        self.assertContains(page, 'id="button-reset-forbids"')
        self.assertContains(page, 'data-url="%s"' % self._url())
        self.assertContains(page, 'id="forbids-reset-ask"')
        self.assertContains(page, 'id="forbids-reset-yes"')


class TheForbidResetOnRetroTests(TheForbidResetTests):

    VERSION = 'retro'

    def test_the_list_is_the_versions_own(self):
        set_current_game_version('dofus3')
        dofus3 = get_default_exclusions(None)
        set_current_game_version(self.VERSION)
        self.assertNotEqual(dofus3, self.defaults)
