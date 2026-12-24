# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A slot the player keeps empty is stored on the build, sent to the search, and released when the player says so."""
from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.coaching_view import create_build
from chardata.fashion_action import _model_input
from chardata.lock_forbid import get_empty_slots
from fashionistapulp.structure import set_current_game_version


class ASlotKeptEmptyTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.request = RequestFactory().get('/')
        self.request.user = User.objects.create_user('emptier', 'emptier@example.test', 'pw')
        self.request.game_version = 'dofus3'
        self.char = create_build(self.request, 'Feca', 120, {'cha'}, 'dofus3')
        self.client.force_login(self.request.user)

    def keep(self, slot, empty):
        answer = self.client.post('/setslotlockempty/%d/' % self.char.pk,
                                  {'slot': slot, 'locked': empty})
        self.char.refresh_from_db()
        return answer.status_code

    def sent(self):
        return list(_model_input(self.request, self.char, {'vit': 1}).empty_slot_types)

    def test_the_slot_reaches_the_search_until_it_is_released(self):
        self.assertEqual(200, self.keep('hat', 'true'))
        self.keep('pet', 'true')
        self.assertEqual(['hat', 'pet'], sorted(self.sent()))
        self.keep('hat', 'false')
        self.assertEqual(['pet'], self.sent())

    def test_an_unknown_slot_is_refused(self):
        self.assertEqual(400, self.keep('nose', 'true'))
        self.assertEqual([], get_empty_slots(self.char))
