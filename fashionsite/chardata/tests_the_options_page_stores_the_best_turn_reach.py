# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The options page stores the best turn reach, and a build that never chose one keeps its options."""
import pickle
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.char_blobs import read_char_blob
from chardata.coaching_view import create_build
from chardata import options_view
from chardata.models import Char
from chardata.options import get_available_options
from chardata.turn_reach import MELEE, MIXED, OPTION, RANGED, reach_offered, turn_reach
from fashionistapulp.structure import set_current_game_version


class TheOptionsPageStoresTheReachTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('reachowner', 'reachowner@test.local', 'pw-1234')
        self.client.force_login(self.owner)
        set_current_game_version('dofus3')
        request = RequestFactory().post('/')
        request.user = self.owner
        self.char = create_build(request, 'Osamodas', 200, {'str'}, 'dofus3')

    def stored(self):
        char = Char.objects.get(id=self.char.id)
        return read_char_blob(char.options, {}, 'options', char)

    def post_options(self, extra):
        return self.client.post('/optionspost/%d/' % self.char.id,
                                dict({'ap_exo': 'no', 'mp_exo': 'no'}, **extra))

    def test_mixed_posted_on_a_build_without_the_choice_stores_nothing(self):
        self.post_options({})
        without = self.stored()
        self.post_options({OPTION: MIXED})
        self.assertEqual(without, self.stored())
        self.assertNotIn(OPTION, self.stored())

    def test_each_mode_posted_is_stored_and_read_back(self):
        for reach in (RANGED, MELEE, MIXED):
            with self.subTest(reach=reach):
                self.post_options({OPTION: reach})
                self.assertEqual(reach, self.stored()[OPTION])
                self.assertEqual(reach, turn_reach(Char.objects.get(id=self.char.id)))

    def test_an_unknown_mode_is_not_stored(self):
        self.post_options({OPTION: RANGED})
        self.post_options({OPTION: 'far'})
        self.assertEqual(RANGED, self.stored()[OPTION])

    def test_the_options_page_checks_the_stored_mode(self):
        self.post_options({OPTION: RANGED})
        page = self.client.get('/options/%d/' % self.char.id)
        self.assertEqual(200, page.status_code)
        self.assertContains(page, 'name="turn_reach"', count=3)
        self.assertContains(page, '<input checked class="change-modifies-state" name="turn_reach" '
                                  'type="radio" value="ranged">', count=1, html=True)


class TheChoiceIsOfferedWhereTheGameGivesWeaponRangesTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('reachversions', 'reachversions@test.local', 'pw-1234')
        self.client.force_login(self.owner)

    def build(self, version):
        set_current_game_version(version)
        request = RequestFactory().post('/')
        request.user = self.owner
        return create_build(request, 'Iop', 200, {'str'}, version)

    def test_the_choice_is_offered_where_the_weapons_carry_a_range(self):
        self.assertTrue(reach_offered('dofus3'))
        set_current_game_version('dofus3')
        self.assertTrue(get_available_options()['turn_reach'])

    def test_a_version_without_weapon_ranges_reads_a_stored_ranged_as_mixed(self):
        char = self.build('retro')
        char.options = pickle.dumps(dict(read_char_blob(char.options, {}, 'options', char),
                                         **{OPTION: RANGED}))
        char.save()
        with mock.patch('chardata.turn_reach.reach_offered', return_value=False), \
                mock.patch('chardata.options.reach_offered', return_value=False), \
                mock.patch('chardata.options_view.reach_offered', return_value=False):
            char = Char.objects.get(id=char.id)
            self.assertEqual(MIXED, turn_reach(char))
            self.assertFalse(get_available_options()['turn_reach'])
            page = self.client.get('/retro/options/%d/' % char.id)
            self.assertEqual(200, page.status_code)
            self.assertNotContains(page, 'name="turn_reach"')
            self.client.post('/retro/optionspost/%d/' % char.id,
                             {'ap_exo': '0', 'mp_exo': '0', OPTION: MELEE})
            char = Char.objects.get(id=char.id)
            self.assertEqual(RANGED, read_char_blob(char.options, {}, 'options', char)[OPTION])
            self.assertEqual(MIXED, turn_reach(char))

    def test_wakfu_is_not_offered_the_choice(self):
        self.assertFalse(reach_offered('wakfu'))

    def test_the_wakfu_options_page_has_no_box(self):
        char = self.build('wakfu')
        request = RequestFactory().get('/wakfu/options/%d/' % char.id)
        request.user = self.owner
        request.session = self.client.session
        request.game_version = 'wakfu'
        page = options_view.options(request, char.id)
        self.assertEqual(200, page.status_code)
        self.assertNotIn(b'name="turn_reach"', page.content)
        self.assertNotIn(b'turn-reach-box', page.content)
