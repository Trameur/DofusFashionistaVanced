# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Options section of the build details page shows the stored options and saves only the groups it marks, as /optionspost/ saves them."""
import json
import pickle
import re

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.char_blobs import read_char_blob
from chardata.fashion_action import get_options as solver_options
from chardata.lock_forbid import add_items_to_exclusions, get_all_exclusions_ids
from chardata.models import Char, InventoryFolder
from chardata.options import DOFUS_OPTIONS, get_available_options, get_options
from chardata.setup_options import EDIT_GROUPS, SOLVER_DEFAULTS, _option_keys
from chardata.smart_build import get_char_aspects
from chardata.tests_every_preset_keeps_its_weights_and_minimums import VERSIONS, _version_path
from chardata.tests_the_hand_door_saves_no_minimum_as_the_setup_panel_says import one_element_box
from chardata.tests_the_setup_creation_doors_support import door_fields
from chardata.tests_the_setup_page_draws_the_live_weights_panel import _Page
from chardata.tests_the_setup_preview_matches_the_build_the_door_creates import classes_of
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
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


def dofus_ids(version, keys):
    """The game ids of these Dofus, read from the version's item list."""
    set_current_game_version(version)
    structure = get_structure()
    return {int(structure.get_item_by_name(DOFUS_OPTIONS[key]).id) for key in keys}


def dofus_keys(version, highest=None, lowest=None):
    set_current_game_version(version)
    structure = get_structure()
    keys = []
    for entry in get_available_options()['dofuses']:
        level = structure.get_item_by_name(DOFUS_OPTIONS[entry['key']]).level
        if (highest is None or level <= highest) and (lowest is None or level > lowest):
            keys.append(entry['key'])
    return keys


class _PageSaves(_EditPage):

    def page_dofus_changes(self, char, wanted):
        """The dofus_add and dofus_remove fields the page posts to reach `wanted` (the Dofus left checked) from the stored boxes."""
        char = self.reload(char)
        options = get_options(char)
        fields = []
        for key in dofus_keys(char.game_version, highest=char.level):
            if options['dofuses'][key] and key not in wanted:
                fields.append(('dofus_add', key))
            elif not options['dofuses'][key] and key in wanted:
                fields.append(('dofus_remove', key))
        return fields


class AChangedGroupStoresWhatTheOptionsPageStoresTests(_PageSaves):

    def test_a_changed_group_stores_exactly_what_optionspost_stores_for_the_same_input(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                by_options_page = self.create(version)
                by_edit_page = self.create(version)
                start = self.options(by_edit_page)
                fields = contrary_options(version)
                self.post(version, '/optionspost/%d/' % by_options_page.pk, fields)
                kept = {key for key, value in fields if value == 'on'}
                self.save(by_edit_page, fields + all_markers() + self.page_dofus_changes(by_edit_page, kept))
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

    def test_a_prysmaradite_only_change_writes_only_prysmaradite(self):
        char = self.create('dofus3')
        start = self.options(char)
        excluded = self.excluded(char)
        self.save(char, [('trophies', 'on'), ('setup_options', 'prysmaradite')])
        stored = self.options(char)
        self.assertFalse(stored['prysmaradite'])
        self.assertEqual(start, dict(stored, prysmaradite=start['prysmaradite']))
        self.assertEqual(excluded, self.excluded(char))

    def test_the_item_source_group_stores_an_own_folder_and_refuses_another_players(self):
        mine = InventoryFolder.objects.create(user=self.owner, name='mine', game_version='dofus3')
        other = User.objects.create_user('edit-options-other', 'other@test.local', 'pw-edit-options-4')
        theirs = InventoryFolder.objects.create(user=other, name='theirs', game_version='dofus3')
        char = self.create('dofus3')
        values = drawn(self.edit_page(char))
        self.assertEqual('all', values['inventory_mode'])
        self.save(char, [('inventory_mode', 'only'), ('inventory_folder', str(mine.id)),
                         ('setup_options', 'inventory')])
        stored = self.options(char)
        self.assertEqual(('only', mine.id), (stored['inventory_mode'], stored['inventory_folder']))
        values = drawn(self.edit_page(char))
        self.assertEqual(('only', str(mine.id)), (values['inventory_mode'], values['inventory_folder']))
        self.save(char, [('inventory_mode', 'mixed'), ('inventory_folder', str(theirs.id)),
                         ('setup_options', 'inventory')])
        stored = self.options(char)
        self.assertEqual(('all', None), (stored['inventory_mode'], stored['inventory_folder']))


class TheDofusBoxesForbidOnlyWhatThePageChangedTests(_PageSaves):

    def test_the_unchecked_dofus_are_forbidden_and_the_checked_ones_allowed_by_their_game_ids(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version, level=150)
                usable = dofus_keys(version, highest=150)
                before = set(self.excluded(char))
                forbid, allow = usable[1::2], usable[::4]
                fields = ([('dofus_add', key) for key in forbid if key not in allow]
                          + [('dofus_remove', key) for key in allow])
                self.save(char, fields + [('setup_options', 'dofus')])
                expected = ((before | dofus_ids(version, set(forbid) - set(allow)))
                            - dofus_ids(version, allow))
                self.assertEqual(expected, set(self.excluded(char)))

    def test_a_forbid_made_between_load_and_save_survives_a_trophies_only_save(self):
        char = self.create('dofus3')
        page = self.page_dofus_changes(char, set(dofus_keys('dofus3')))
        forbidden = dofus_keys('dofus3')[0]
        set_current_game_version('dofus3')
        add_items_to_exclusions(self.reload(char), list(dofus_ids('dofus3', [forbidden])))
        boxes = [(key, 'on') for key in dofus_keys('dofus3')]
        self.save(char, boxes + page + [('setup_options', 'trophies')])
        self.assertIn(dofus_ids('dofus3', [forbidden]).pop(), self.excluded(char))
        self.assertFalse(self.options(char)['trophies'])

    def test_a_stale_page_drawn_at_a_lower_level_forbids_nothing_above_it(self):
        char = self.create('dofus3', level=200)
        before = set(self.excluded(char))
        below = dofus_keys('dofus3', highest=150)
        boxes = [(key, 'on') for key in below[1:]]
        self.save(char, boxes + [('dofus_add', below[0]), ('setup_options', 'dofus')], level=150)
        self.assertEqual(before | dofus_ids('dofus3', [below[0]]), set(self.excluded(char)))

    def test_an_unknown_dofus_key_and_a_key_in_both_lists_change_nothing(self):
        char = self.create('dofus3')
        before = self.excluded(char)
        key = dofus_keys('dofus3')[0]
        self.save(char, [('dofus_add', 'notadofus'), ('dofus_remove', '../x'), ('dofus_add', key),
                         ('dofus_remove', key), ('setup_options', 'dofus')])
        self.assertEqual(before, self.excluded(char))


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

    def test_a_policy_chosen_in_the_section_wins_over_the_restart_of_a_level_change(self):
        for policy, stored in (('no', False), ('cawwot', 'cawwot'), ('lightset', 'lightset')):
            with self.subTest(policy=policy):
                char = self.create('dofus3')
                self.save(char, [('reapply', 'reapply'), ('dofus', policy),
                                 ('setup_options', 'policy')], level=100)
                self.assertEqual(stored, self.options(char)['dofus'])


class TheEditPageShowsWhatTheSolverReadsTests(_EditPage):

    def test_an_old_level_200_build_without_the_prysmaradite_key_shows_it_off_and_keeps_it_absent(self):
        char = self.reload(self.create('dofus3'))
        options = read_char_blob(char.options, {}, 'options', char)
        del options['prysmaradite']
        char.options = pickle.dumps(options)
        char.save()
        self.assertTrue(get_options(self.reload(char))['prysmaradite'])
        self.assertIsNone(drawn(self.edit_page(char))['prysmaradite'])
        self.save(char, [('trophies', 'on')])
        self.assertNotIn('prysmaradite', self.options(char))

    def test_the_shown_defaults_are_what_the_solver_reads_for_a_build_without_options(self):
        char = self.reload(self.create('dofus3'))
        char.options = pickle.dumps({})
        char.save()
        request = RequestFactory().get('/')
        request.user = self.owner
        read = solver_options(request, char.pk)
        for key, value in SOLVER_DEFAULTS.items():
            self.assertEqual(read[key], value, key)
        values = drawn(self.edit_page(char))
        for key in ('dragoturkey', 'seemyool', 'rhineetle', 'prysmaradite', 'trophies'):
            self.assertEqual('on' if read[key] else None, values[key], key)
        self.assertEqual('yes' if read['shields'] else 'no', values['shields'])

    def test_lightset_on_a_version_without_set_limiting_trophies_is_summed_up_as_the_radio_shows(self):
        version = next(v for v in VERSIONS if not self._limits(v))
        char = self.reload(self.create(version))
        options = read_char_blob(char.options, {}, 'options', char)
        options['dofus'] = 'lightset'
        char.options = pickle.dumps(options)
        char.save()
        html = self.edit_page(char)
        self.assertEqual('yes', drawn(html)['dofus'])
        chosen = re.search(r'id="setup-more-chosen"[^>]*>([^<]*)<', html).group(1)
        self.assertNotIn('Dofus and trophies', chosen)

    def _limits(self, version):
        set_current_game_version(version)
        return get_available_options()['set_limit_trophies']


class TheScriptPostsOnlyTheDofusThePlayerChangedTests(TestCase):

    def test_an_unchecked_box_is_added_a_checked_one_removed_and_a_greyed_one_left_out(self):
        changes = run_script(self, 'return setupMoreDofusChanges(["ochre", "vulbis", "ice", "crimson"],'
                                   ' {ochre: "on", vulbis: null, ice: null, crimson: "on"},'
                                   ' {ochre: null, vulbis: "on", ice: null, crimson: "on"});')
        self.assertEqual({'add': ['ochre'], 'remove': ['vulbis']}, changes)

    def test_a_section_edited_while_the_save_was_in_flight_is_told_apart(self):
        self.assertEqual([True, False], run_script(
            self, 'return [setupMoreDiffers(["ap_exo", "rhineetle"], {ap_exo: "yes", rhineetle: "on"},'
                  ' {ap_exo: "no", rhineetle: "on"}),'
                  ' setupMoreDiffers(["ap_exo"], {ap_exo: "yes"}, {ap_exo: "yes"})];'))
