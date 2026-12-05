# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The options page stores the minimum cast distance of a Ranged turn only, and only when the player moved it."""
import pickle
import re

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.char_blobs import read_char_blob
from chardata.coaching_view import create_build
from chardata.models import Char
from chardata.turn_reach import (DISTANCE_OPTION, MELEE, MIN_DISTANCE, MIXED, OPTION, RANGED,
                                 distance_offered, longest_distance, reach_offered, turn_distance)
from chardata.weapon_terms import VERSIONS
from fashionistapulp.structure import set_current_game_version

DISTANCE = 10


def _field(page):
    """{attribute: value} of the distance input of an options page."""
    tag = re.search(r'<input[^>]*name="turn_distance"[^>]*>', page.content.decode('utf-8')).group(0)
    return {name: value for name, value in re.findall(r'([a-z-]+)(?:="([^"]*)")?', tag[len('<input'):])}


class TheOptionsPageStoresTheDistanceTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('distanceowner', 'distanceowner@test.local', 'pw-1234')
        self.client.force_login(self.owner)
        set_current_game_version('dofus3')
        request = RequestFactory().post('/')
        request.user = self.owner
        self.char = create_build(request, 'Cra', 200, {'agi'}, 'dofus3')

    def stored(self):
        char = Char.objects.get(id=self.char.id)
        return read_char_blob(char.options, {}, 'options', char)

    def post_options(self, extra):
        return self.client.post('/optionspost/%d/' % self.char.id,
                                dict({'ap_exo': 'no', 'mp_exo': 'no'}, **extra))

    def test_the_distance_is_not_stored_when_ranged_is_not_chosen(self):
        for reach in (MIXED, MELEE):
            with self.subTest(reach=reach):
                self.post_options({OPTION: reach, DISTANCE_OPTION: str(DISTANCE)})
                self.assertNotIn(DISTANCE_OPTION, self.stored())
        self.assertEqual(MELEE, self.stored()[OPTION])
        self.post_options({DISTANCE_OPTION: str(DISTANCE)})
        self.assertNotIn(DISTANCE_OPTION, self.stored())

    def test_a_ranged_distance_is_stored_and_read_back(self):
        self.post_options({OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        self.assertEqual(DISTANCE, self.stored()[DISTANCE_OPTION])
        self.assertEqual(DISTANCE, turn_distance(Char.objects.get(id=self.char.id)))

    def test_the_default_on_a_build_that_never_chose_stores_nothing(self):
        self.post_options({OPTION: RANGED, DISTANCE_OPTION: str(MIN_DISTANCE)})
        self.assertEqual(RANGED, self.stored()[OPTION])
        self.assertNotIn(DISTANCE_OPTION, self.stored())
        self.assertEqual(MIN_DISTANCE, turn_distance(Char.objects.get(id=self.char.id)))

    def test_going_back_to_two_after_a_distance_stores_two(self):
        self.post_options({OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        self.post_options({OPTION: RANGED, DISTANCE_OPTION: str(MIN_DISTANCE)})
        self.assertEqual(MIN_DISTANCE, self.stored()[DISTANCE_OPTION])

    def test_a_distance_out_of_bounds_is_not_stored(self):
        self.post_options({OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        for posted in (str(MIN_DISTANCE - 1), str(longest_distance('dofus3') + 1), '7.5', 'far', ''):
            with self.subTest(posted=posted):
                self.post_options({OPTION: RANGED, DISTANCE_OPTION: posted})
                self.assertEqual(DISTANCE, self.stored()[DISTANCE_OPTION])

    def test_a_stored_distance_is_kept_but_not_read_once_the_build_leaves_ranged(self):
        self.post_options({OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        self.post_options({OPTION: MIXED})
        self.assertEqual(DISTANCE, self.stored()[DISTANCE_OPTION])
        self.assertEqual(MIN_DISTANCE, turn_distance(Char.objects.get(id=self.char.id)))

    def test_the_field_is_shown_and_enabled_in_ranged_only(self):
        self.post_options({OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        page = self.client.get('/project/%d/' % self.char.id)
        self.assertEqual(200, page.status_code)
        self.assertContains(page, 'name="turn_distance"', count=1)
        field = _field(page)
        self.assertEqual((str(MIN_DISTANCE), str(longest_distance('dofus3')), str(DISTANCE)),
                         (field['min'], field['max'], field['value']))
        self.assertNotIn('disabled', field)
        self.assertNotContains(page, 'turn-distance-off')
        self.post_options({OPTION: MIXED})
        page = self.client.get('/project/%d/' % self.char.id)
        self.assertContains(page, 'turn-distance-off', count=1)
        self.assertIn('disabled', _field(page))
        self.assertEqual(str(DISTANCE), _field(page)['value'])


class TheDistanceFollowsTheReachGateTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('distanceretro', 'distanceretro@test.local', 'pw-1234')
        self.client.force_login(self.owner)

    def test_retro_whose_search_does_not_seek_range_stores_and_reads_no_distance(self):
        set_current_game_version('retro')
        request = RequestFactory().post('/')
        request.user = self.owner
        char = create_build(request, 'Cra', 200, {'agi'}, 'retro')
        self.client.post('/retro/optionspost/%d/' % char.id,
                         {'ap_exo': '0', 'mp_exo': '0', OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        char = Char.objects.get(id=char.id)
        self.assertNotIn(DISTANCE_OPTION, read_char_blob(char.options, {}, 'options', char))
        char.options = pickle.dumps(dict(read_char_blob(char.options, {}, 'options', char),
                                         **{OPTION: RANGED, DISTANCE_OPTION: DISTANCE}))
        char.save()
        self.assertEqual(MIN_DISTANCE, turn_distance(Char.objects.get(id=char.id)))
        page = self.client.get('/retro/project/%d/' % char.id)
        self.assertEqual(200, page.status_code)
        self.assertNotContains(page, 'name="turn_distance"')

    def test_a_version_whose_search_does_not_seek_range_offers_the_reach_but_not_the_distance(self):
        set_current_game_version('beta')
        self.assertTrue(reach_offered('beta'))
        self.assertNotIn('beta', VERSIONS)
        request = RequestFactory().post('/')
        request.user = self.owner
        char = create_build(request, 'Cra', 200, {'agi'}, 'beta')
        self.client.post('/beta/optionspost/%d/' % char.id,
                         {'ap_exo': 'no', 'mp_exo': 'no', OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        char = Char.objects.get(id=char.id)
        stored = read_char_blob(char.options, {}, 'options', char)
        self.assertEqual(RANGED, stored[OPTION])
        self.assertNotIn(DISTANCE_OPTION, stored)
        char.options = pickle.dumps(dict(stored, **{DISTANCE_OPTION: DISTANCE}))
        char.save()
        self.assertEqual(MIN_DISTANCE, turn_distance(Char.objects.get(id=char.id)))
        page = self.client.get('/beta/project/%d/' % char.id)
        self.assertEqual(200, page.status_code)
        self.assertContains(page, 'name="turn_reach"', count=3)
        self.assertNotContains(page, 'name="turn_distance"')

    def test_the_distance_is_offered_where_the_search_seeks_range(self):
        for version in ('dofus3', 'beta', 'retro', 'dofus2'):
            with self.subTest(version=version):
                self.assertEqual(version in VERSIONS and reach_offered(version),
                                 distance_offered(version))
        self.assertTrue(distance_offered('dofus3'))
