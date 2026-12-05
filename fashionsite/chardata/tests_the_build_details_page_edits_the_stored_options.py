# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Options section of the build details page shows the stored options and saves only the groups it marks, as /optionspost/ saves them."""
import json
import re

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.char_blobs import read_char_blob
from chardata.lock_forbid import get_all_exclusions_ids
from chardata.models import Char
from chardata.options import DOFUS_OPTIONS, get_available_options, get_options
from chardata.options_view import apply_posted_dofus
from chardata.setup_options import EDIT_GROUPS, _option_keys
from chardata.smart_build import get_char_aspects
from chardata.tests_every_preset_keeps_its_weights_and_minimums import VERSIONS, _version_path
from chardata.tests_the_hand_door_saves_no_minimum_as_the_setup_panel_says import one_element_box
from chardata.tests_the_setup_creation_doors_support import door_fields
from chardata.tests_the_setup_page_draws_the_live_weights_panel import _Page
from chardata.tests_the_setup_preview_matches_the_build_the_door_creates import classes_of
from chardata.turn_reach import DISTANCE_OPTION, OPTION as REACH_OPTION, RANGED, reach_offered
from fashionistapulp.structure import get_structure, set_current_game_version

SECTION = 'setup-more'


def contrary_options(version):
    """An options form set against what a new build starts with, on every row the version offers."""
    set_current_game_version(version)
    available = get_available_options()
    if available['exo_per_item']:
        fields = [('ap_exo', '0'), ('mp_exo', '2'), ('range_exo', '1')]
    else:
        fields = [('ap_exo', 'no'), ('mp_exo', 'gelano' if available['gelano'] else 'no'),
                  ('range_exo', 'yes')]
    fields += [(entry['key'], 'on') for entry in available['dofuses'][:1]]
    fields += [('dofus', 'cawwot'), ('shields', 'no')]
    if available['temporix']:
        fields.append(('temporix', 'on'))
    if available['dracorune_slots']:
        fields.append(('dracorunes', '2'))
    if available['transcendence_slots']:
        fields.append(('transcendence', '1'))
    return fields


def offered_keys(version):
    set_current_game_version(version)
    available = get_available_options()
    return {key for group in EDIT_GROUPS for key in _option_keys(group, available)}


def all_markers():
    return [('setup_options', group) for group in EDIT_GROUPS]


class _EditPage(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('edit-options', 'edit-options@test.local', 'pw-edit-options-3')

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.client.force_login(self.owner)

    def post(self, version, path, fields):
        data = {}
        for key, value in fields:
            data.setdefault(key, []).append(value)
        set_current_game_version(version)
        return self.client.post(_version_path(version, path), data)

    def create(self, version, level=200):
        char_class = sorted(classes_of(version))[0]
        fields = door_fields('byhand', char_class, level, one_element_box(version))
        self.assertEqual(302, self.post(version, '/createproject/', fields).status_code)
        return Char.objects.filter(owner=self.owner).order_by('-id').first()

    def reload(self, char):
        set_current_game_version(char.game_version)
        return Char.objects.get(pk=char.pk)

    def options(self, char):
        char = self.reload(char)
        return read_char_blob(char.options, {}, 'options', char)

    def excluded(self, char):
        return sorted(get_all_exclusions_ids(self.reload(char)))

    def identity(self, char, level=None):
        char = self.reload(char)
        fields = [('project', char.name), ('charname', char.char_name),
                  ('level', str(char.level if level is None else level)), ('class', char.char_class)]
        return fields + [('check_%s' % aspect, 'on') for aspect in sorted(get_char_aspects(char))]

    def save(self, char, fields, level=None):
        response = self.post(char.game_version, '/saveproject/%d/' % char.pk,
                             self.identity(char, level) + list(fields))
        self.assertEqual(200, response.status_code)
        return response

    def edit_page(self, char):
        set_current_game_version(char.game_version)
        response = self.client.get(_version_path(char.game_version, '/project/%d/' % char.pk))
        self.assertEqual(200, response.status_code)
        return response.content.decode('utf-8')


def drawn(html):
    """The value each control of the Options section shows: the checked box or radio, the typed number."""
    page = _Page(html)
    values = {}
    for tag in ('input', 'select', 'option'):
        for attrs, ancestors in page.find(tag):
            if not page.inside(ancestors, 'details', SECTION):
                continue
            if tag == 'option':
                select = [a for name, a in ancestors if name == 'select'][-1]
                if 'selected' in attrs:
                    values[select['name']] = attrs['value']
                continue
            if 'name' not in attrs or attrs.get('type') == 'hidden':
                continue
            values.setdefault(attrs['name'], None)
            if attrs.get('type') in ('radio', 'checkbox'):
                if 'checked' in attrs:
                    values[attrs['name']] = attrs.get('value') or 'on'
            elif tag == 'input':
                values[attrs['name']] = attrs.get('value')
    return values


class TheEditPageShowsTheStoredOptionsTests(_EditPage):

    def test_the_edit_page_shows_the_stored_options_on_every_version(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                fields = contrary_options(version)
                self.assertEqual(200, self.post(version, '/optionspost/%d/' % char.pk, fields).status_code)
                values = drawn(self.edit_page(char))
                available = get_available_options()
                posted = dict(fields)
                for name in ('ap_exo', 'mp_exo', 'range_exo', 'dofus', 'shields', 'temporix',
                             'dracorunes', 'transcendence'):
                    if name in posted:
                        self.assertEqual(posted[name], values[name], name)
                for name in _option_keys('mounts', available) + _option_keys('dofus', available):
                    self.assertIsNone(values[name], name)
                for index, entry in enumerate(available['dofuses']):
                    self.assertEqual('on' if index == 0 else None, values[entry['key']], entry['key'])

    def test_the_edit_page_draws_no_scroll_or_points_row_and_no_creation_note(self):
        char = self.create('dofus3')
        values = drawn(self.edit_page(char))
        self.assertNotIn('scrolling', values)
        self.assertNotIn('choose_stats', values)
        self.assertNotIn('setup-more-cawwot', self.edit_page(char))

    def test_the_folded_section_says_what_is_set(self):
        char = self.create('dofus3')
        self.post('dofus3', '/optionspost/%d/' % char.pk, contrary_options('dofus3'))
        html = self.edit_page(char)
        chosen = re.search(r'id="setup-more-chosen"[^>]*>([^<]*)<', html).group(1)
        forbidden = len(get_available_options()['dofuses']) - 1
        self.assertIn('%d Dofus forbidden' % forbidden, chosen)
        self.assertIn('Exos: MP (Only Gelano), Range', chosen)
        self.assertIn('Shields: No', chosen)

    def test_the_page_state_carries_the_values_the_discard_restores(self):
        char = self.create('retro')
        self.post('retro', '/optionspost/%d/' % char.pk, contrary_options('retro'))
        html = self.edit_page(char)
        state = json.loads(re.search(r'var initialState = (\{.*?\});\n', html).group(1))
        values = drawn(html)
        for name, value in state['more']['values'].items():
            if name in values:
                self.assertEqual(value, values[name], name)


class ASaveWithoutTheGroupWritesNothingTests(_EditPage):

    def test_a_save_without_the_group_leaves_the_options_and_exclusions_blobs_byte_identical(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                turn = [(REACH_OPTION, RANGED), (DISTANCE_OPTION, '10')] if reach_offered(version) else []
                self.post(version, '/optionspost/%d/' % char.pk, contrary_options(version) + turn)
                before = self.reload(char)
                fields = [('ap_exo', 'yes'), ('mp_exo', 'yes'), ('range_exo', 'no'), ('dofus', 'no'),
                          ('shields', 'yes'), ('dracorunes', '0'), ('transcendence', '0')]
                self.save(char, fields + turn)
                after = self.reload(char)
                self.assertEqual(bytes(before.options), bytes(after.options))
                self.assertEqual(bytes(before.exclusions), bytes(after.exclusions))

    def test_an_unknown_or_creation_only_group_changes_nothing(self):
        char = self.create('dofus3')
        before = self.reload(char)
        self.save(char, [('setup_options', 'scrolls'), ('setup_options', 'points'),
                         ('setup_options', 'unknown'), ('choose_stats', 'choose_stats'),
                         ('scrolling', 'clean')])
        after = self.reload(char)
        self.assertEqual(bytes(before.options), bytes(after.options))
        self.assertEqual(before.allow_points_distribution, after.allow_points_distribution)


class AChangedGroupStoresWhatTheOptionsPageStoresTests(_EditPage):

    def test_a_changed_group_stores_exactly_what_optionspost_stores_for_the_same_input(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                by_options_page = self.create(version)
                by_edit_page = self.create(version)
                start = self.options(by_edit_page)
                fields = contrary_options(version)
                self.post(version, '/optionspost/%d/' % by_options_page.pk, fields)
                self.save(by_edit_page, fields + all_markers())
                wanted = self.options(by_options_page)
                stored = self.options(by_edit_page)
                offered = offered_keys(version)
                for key in set(wanted) | set(stored):
                    if key in offered:
                        self.assertEqual(wanted.get(key), stored.get(key), key)
                    else:
                        self.assertEqual(start.get(key), stored.get(key), key)
                self.assertEqual(self.excluded(by_options_page), self.excluded(by_edit_page))

    def test_one_group_stores_its_own_keys_only(self):
        char = self.create('dofus3')
        start = self.options(char)
        self.save(char, contrary_options('dofus3') + [('setup_options', 'shields')])
        stored = self.options(char)
        self.assertFalse(stored['shields'])
        self.assertEqual(start, {key: value for key, value in stored.items() if key != 'shields'})


class TheDofusBoxesForbidAsTheOptionsPageForbidsTests(_EditPage):

    def boxes(self, version, level):
        set_current_game_version(version)
        structure = get_structure()
        return [(entry['key'], 'on') for entry in get_available_options()['dofuses']
                if structure.get_item_by_name(DOFUS_OPTIONS[entry['key']]).level <= level][1::2]

    def test_the_dofus_boxes_write_the_same_exclusions_as_apply_posted_dofus(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                direct = self.create(version, level=150)
                by_edit_page = self.create(version, level=150)
                boxes = self.boxes(version, 150)
                request = RequestFactory().post('/', dict(boxes))
                set_current_game_version(version)
                apply_posted_dofus(request, self.reload(direct))
                self.save(by_edit_page, boxes + [('setup_options', 'dofus')])
                self.assertEqual(self.excluded(direct), self.excluded(by_edit_page))

    def test_a_dofus_greyed_on_the_page_keeps_its_exclusion_when_the_same_save_raises_the_level(self):
        char = self.create('dofus3', level=150)
        set_current_game_version('dofus3')
        structure = get_structure()
        greyed = {int(structure.get_item_by_name(DOFUS_OPTIONS[entry['key']]).id)
                  for entry in get_available_options()['dofuses']
                  if structure.get_item_by_name(DOFUS_OPTIONS[entry['key']]).level > 150}
        self.assertTrue(greyed)
        before = set(self.excluded(char)) & greyed
        self.save(char, self.boxes('dofus3', 150) + [('setup_options', 'dofus')], level=200)
        self.assertEqual(before, set(self.excluded(char)) & greyed)


class ALevelChangeMovesNoOptionTests(_EditPage):

    def test_a_level_change_on_the_edit_page_moves_no_option(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                before = self.reload(char)
                self.save(char, [], level=100)
                after = self.reload(char)
                self.assertEqual(100, after.level)
                self.assertEqual(bytes(before.options), bytes(after.options))
                self.assertEqual(bytes(before.exclusions), bytes(after.exclusions))

    def test_a_level_change_with_the_restart_box_keeps_the_exos_mounts_and_trophies(self):
        kept = ('ap_exo', 'mp_exo', 'range_exo', 'dragoturkey', 'seemyool', 'rhineetle',
                'prysmaradite', 'trophies', 'turq_dofus')
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                before = get_options(self.reload(char))
                self.save(char, [('reapply', 'reapply')], level=100)
                after = get_options(self.reload(char))
                self.assertEqual({key: before.get(key) for key in kept},
                                 {key: after.get(key) for key in kept})
