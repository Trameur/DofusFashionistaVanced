# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build creation and build details page offers the Best turn reach of the options page, stored in the same options blob."""
import json
import re

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.char_blobs import read_char_blob
from chardata.models import Char
from chardata.turn_reach import DISTANCE_OPTION, MELEE, MIN_DISTANCE, MIXED, OPTION, RANGED, reach_offered
from fashionistapulp.structure import set_current_game_version

DISTANCE = 10


def _path(version, path):
    return path if version == 'dofus3' else '/%s%s' % (version, path)


def _tag(page, pattern):
    match = re.search(pattern, page)
    return match.group(0) if match else None


def _checked_reach(page):
    for tag in re.findall(r'<input[^>]*name="turn_reach"[^>]*>', page):
        if ' checked' in tag:
            return re.search(r'value="([a-z]+)"', tag).group(1)
    return None


def _distance_field(page):
    return _tag(page, r'<input[^>]*name="turn_distance"[^>]*>')


class _SetupPage(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        self.owner = User.objects.create_user('setupreach', 'setupreach@test.local', 'pw-setup-reach-1')
        self.client.force_login(self.owner)

    def create(self, extra=None):
        fields = {'project': 'Reach', 'charname': 'Reach', 'level': '200', 'class': 'Cra',
                  'check_agi': 'on', 'byhand': 'byhand'}
        fields.update(extra or {})
        response = self.client.post('/createproject/', fields)
        self.assertEqual(302, response.status_code)
        return Char.objects.filter(owner=self.owner).order_by('-id').first()

    def stored(self, char):
        char = Char.objects.get(pk=char.pk)
        return read_char_blob(char.options, {}, 'options', char)

    def page(self, path):
        response = self.client.get(path)
        self.assertEqual(200, response.status_code)
        return response.content.decode('utf-8')


class TheCreationPageShowsTheChoiceWhereTheVersionOffersItTests(_SetupPage):

    def test_the_creation_page_shows_the_choice_on_every_dofus_version_and_the_distance_on_dofus3(self):
        for version in ('dofus3', 'dofus2', 'touch', 'retro'):
            with self.subTest(version=version):
                self.assertTrue(reach_offered(version))
                set_current_game_version(version)
                page = self.page(_path(version, '/setup/'))
                self.assertEqual(3, page.count('name="turn_reach"'))
                self.assertEqual(1, page.count('id="turn-reach-setup"'))
                self.assertEqual(1 if version == 'dofus3' else 0, page.count('name="turn_distance"'))
                self.assertEqual(version != 'dofus3',
                                 'the search does not pick the weapon by reach yet' in page)

    def test_the_creation_page_starts_on_mixed_with_the_distance_field_disabled_in_its_place(self):
        page = self.page('/setup/')
        self.assertEqual(MIXED, _checked_reach(page))
        field = _distance_field(page)
        self.assertIn(' disabled', field)
        self.assertIn('value="%d"' % MIN_DISTANCE, field)
        self.assertIn('turn-distance-off', page)

    def test_the_choice_sits_outside_the_more_options_section(self):
        page = self.page('/setup/')
        more = page.index('id="setup-more"')
        self.assertLess(page.index('name="turn_reach"'), more)
        self.assertLess(page.index('id="turn-reach-setup"'), page.index('id="advanced-options"'))


class TheCreationPageStoresWhatTheOptionsPageStoresTests(_SetupPage):

    def test_ranged_at_ten_from_the_creation_page_stores_what_the_options_page_stores(self):
        from_setup = self.create({OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        from_options = self.create()
        self.client.post('/optionspost/%d/' % from_options.id,
                         {'ap_exo': 'no', 'mp_exo': 'no', OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        keys = (OPTION, DISTANCE_OPTION)
        setup_blob = {key: self.stored(from_setup).get(key) for key in keys}
        options_blob = {key: self.stored(from_options).get(key) for key in keys}
        self.assertEqual({OPTION: RANGED, DISTANCE_OPTION: DISTANCE}, setup_blob)
        self.assertEqual(options_blob, setup_blob)

    def test_mixed_from_the_creation_page_stores_nothing(self):
        untouched = self.stored(self.create())
        mixed = self.stored(self.create({OPTION: MIXED, DISTANCE_OPTION: str(DISTANCE)}))
        self.assertNotIn(OPTION, mixed)
        self.assertNotIn(DISTANCE_OPTION, mixed)
        self.assertEqual(untouched, mixed)

    def test_ranged_at_two_from_the_creation_page_stores_the_mode_alone(self):
        stored = self.stored(self.create({OPTION: RANGED, DISTANCE_OPTION: str(MIN_DISTANCE)}))
        self.assertEqual(RANGED, stored[OPTION])
        self.assertNotIn(DISTANCE_OPTION, stored)

    def test_retro_stores_the_mode_but_not_the_distance_from_the_creation_page(self):
        set_current_game_version('retro')
        fields = {'project': 'Reach', 'charname': 'Reach', 'level': '200', 'class': 'Cra',
                  'check_agi': 'on', 'byhand': 'byhand', OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)}
        self.assertEqual(302, self.client.post('/retro/createproject/', fields).status_code)
        char = Char.objects.filter(owner=self.owner).order_by('-id').first()
        self.assertEqual('retro', char.game_version)
        self.assertEqual(RANGED, self.stored(char)[OPTION])
        self.assertNotIn(DISTANCE_OPTION, self.stored(char))


class TheEditPageAndTheOptionsPageShareTheValueTests(_SetupPage):

    def test_the_edit_page_shows_the_saved_value(self):
        char = self.create({OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        page = self.page('/project/%d/' % char.id)
        self.assertEqual(RANGED, _checked_reach(page))
        field = _distance_field(page)
        self.assertNotIn(' disabled', field)
        self.assertIn('value="%d"' % DISTANCE, field)
        state = json.loads(re.search(r'var initialState = (\{.*?\});', page).group(1))
        self.assertEqual((RANGED, DISTANCE), (state[OPTION], state[DISTANCE_OPTION]))

    def test_the_options_address_opens_the_details_page_that_reads_the_saved_value(self):
        char = self.create({OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)})
        response = self.client.get('/options/%d/' % char.id)
        self.assertEqual('/project/%d/#options' % char.id, response['Location'])
        page = self.page(response['Location'])
        self.assertEqual(RANGED, _checked_reach(page))
        self.assertIn('value="%d"' % DISTANCE, _distance_field(page))

    def test_the_edit_page_reads_a_value_saved_from_the_options_page(self):
        char = self.create()
        self.client.post('/optionspost/%d/' % char.id,
                         {'ap_exo': 'no', 'mp_exo': 'no', OPTION: MELEE})
        page = self.page('/project/%d/' % char.id)
        self.assertEqual(MELEE, _checked_reach(page))
        self.assertIn(' disabled', _distance_field(page))

    def test_saving_the_edit_page_stores_the_choice_and_answers_it(self):
        char = self.create()
        fields = {'project': 'Reach', 'charname': 'Reach', 'level': '200', 'class': 'Cra',
                  'check_agi': 'on', OPTION: RANGED, DISTANCE_OPTION: str(DISTANCE)}
        response = self.client.post('/saveproject/%d/' % char.id, fields)
        self.assertEqual(200, response.status_code)
        self.assertEqual((RANGED, DISTANCE), (response.json()[OPTION], response.json()[DISTANCE_OPTION]))
        self.assertEqual(RANGED, self.stored(char)[OPTION])
        self.assertEqual(DISTANCE, self.stored(char)[DISTANCE_OPTION])
        fields[OPTION] = MIXED
        del fields[DISTANCE_OPTION]
        self.client.post('/saveproject/%d/' % char.id, fields)
        self.assertEqual(MIXED, self.stored(char)[OPTION])
        self.assertEqual(DISTANCE, self.stored(char)[DISTANCE_OPTION])
