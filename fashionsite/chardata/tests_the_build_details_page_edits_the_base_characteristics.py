# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Base characteristics section of the build details page and of /setup/ stores the table as /initbasestats/ does, only when the player changed it."""
import io
import json
import os
import re
import shutil
import subprocess
import tempfile

from chardata.base_stats_view import MAX_TOTAL_VALUE, section_whole
from chardata.models import Char, CharBaseStats
from chardata.tests_a_setup_option_group_is_stored_only_when_the_player_changed_it import markers
from chardata.tests_every_preset_keeps_its_weights_and_minimums import VERSIONS
from chardata.tests_the_build_details_page_edits_the_stored_options import _EditPage
from chardata.tests_the_hand_door_saves_no_minimum_as_the_setup_panel_says import one_element_box
from chardata.tests_the_setup_creation_doors_support import door_fields
from chardata.tests_the_setup_preview_matches_the_build_the_door_creates import classes_of
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from chardata.wizard_view import HUNDRED
from fashionistapulp.dofus_constants import STATS_NAMES, max_scroll_for_version
from fashionistapulp.structure import set_current_game_version

KEYS = [abr for _name, abr in STATS_NAMES]
ROWS = [('setup_base_stats_row', key) for key in KEYS]
TABLE = [('setup_base_stats', 'table')] + ROWS
DISTRIBUTION = [('setup_base_stats', 'distribution')]
GAME_SCROLL_CAP = {'dofus3': 100, 'beta': 100, 'dofus2': 100, 'touch': 150, 'retro': 101}
SECTION = re.compile(r'''id=["']?characteristics["'\s>]''')


def table_fields(scrolled, points):
    fields = []
    for key, scroll, point in zip(KEYS, scrolled, points):
        fields += [('scrolled_%s' % key, str(scroll)), ('points_%s' % key, str(point))]
    return fields


TYPED = table_fields([37, 0, 100, 12, 55, 3], [300, 0, 101, 7, 0, 250])
OUT_OF_RANGE = table_fields([999, -5, 'abc', 100, 40, 2], [5000, 10, -3, '', 2999, '12x'])
DECIMALS = table_fields(['37.5', '0.4', '99.6', ' 12.49 ', '-0.5', '.5'], ['300.5', '2.', '1e3', '0x10', '7.7', '-3.2'])


def fields_of(values, **changed):
    values = dict(values, **changed)
    return table_fields([values['scrolled_%s' % key] for key in KEYS], [values['points_%s' % key] for key in KEYS])


def section_data(html):
    found = re.search(r'<script[^>]*id=["\']?characteristics-data["\']?[^>]*>(.*?)</script>', html, re.S)
    return json.loads(found.group(1))


class _Section(_EditPage):

    def rows(self, char):
        return list(CharBaseStats.objects.filter(char_id=char.pk).order_by('id')
                    .values_list('id', 'stat', 'total_value', 'scrolled_value'))

    def values(self, char):
        return sorted((stat, total, scrolled) for _id, stat, total, scrolled in self.rows(char))

    def distribution(self, char):
        return self.reload(char).allow_points_distribution

    def type_in(self, char, fields, distribute=False):
        extra = [('choose_stats', 'choose_stats')] if distribute else []
        response = self.post(char.game_version, '/initbasestatspost/%d/' % char.pk, list(fields) + extra)
        self.assertEqual(302, response.status_code)

    def state(self, char):
        html = self.edit_page(char)
        found = re.search(r'var initialState = (\{.*?\});\n', html.replace('\r\n', '\n'))
        return json.loads(found.group(1))

    def create_at(self, version, level):
        char = self.create(version, level)
        self.assertTrue(char.allow_points_distribution)
        return char


class TheEditPageDrawsTheStoredTableTests(_Section):

    def test_the_section_shows_the_stored_scrolls_points_and_box_on_every_version(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.type_in(char, TYPED)
                html = self.edit_page(char)
                data = section_data(html)
                expected = {'choose_stats': False}
                expected.update({'point_cap_%s' % key: '' for key in KEYS})
                for key, (scroll, point) in zip(KEYS, [(37, 300), (0, 0), (100, 101), (12, 7), (55, 0), (3, 250)]):
                    expected['scrolled_%s' % key] = scroll
                    expected['points_%s' % key] = point
                self.assertEqual(expected, data['values'])
                self.assertEqual(MAX_TOTAL_VALUE, data['total'])
                self.assertEqual(max_scroll_for_version(version, 200), data['scroll_caps'][-1][1])
                self.assertTrue(SECTION.search(html))

    def test_the_scroll_to_100_button_is_drawn_only_where_the_cap_is_above_100(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                html = self.edit_page(self.create(version))
                offered = re.search(r'data-scroll=["\']?hundred', html) is not None
                self.assertEqual(max_scroll_for_version(version) > HUNDRED, offered)
                self.assertTrue(re.search(r'data-scroll=["\']?fully', html))
                self.assertTrue(re.search(r'data-scroll=["\']?clean', html))

    def test_the_folded_section_says_what_is_set(self):
        char = self.create('dofus3')
        self.assertIn('100 scrolled', self.edit_page(char))
        self.assertIn('Automatic', self.state(char)['base']['summary'])
        self.type_in(char, TYPED)
        summary = self.state(char)['base']['summary']
        self.assertIn('Scrolled: Vitality 37, Wisdom 0, Strength 100, Intelligence 12, Chance 55, Agility 3',
                      summary)
        self.assertIn('Characteristic points: Vitality 300, Strength 101, Intelligence 7, Agility 250', summary)

    def test_the_page_state_carries_the_table_the_discard_restores_and_the_save_answers_it(self):
        char = self.create('touch')
        self.type_in(char, TYPED)
        state = self.state(char)
        self.assertEqual(section_data(self.edit_page(char))['values'], state['base']['values'])
        answer = self.save(char, TABLE + DISTRIBUTION + table_fields([150] * 6, [1] * 6)
                           + [('choose_stats', 'choose_stats')]).json()
        self.assertEqual(150, answer['base']['values']['scrolled_vit'])
        self.assertEqual(1, answer['base']['values']['points_agi'])
        self.assertTrue(answer['base']['values']['choose_stats'])
        self.assertIn('150 scrolled', answer['base']['summary'])


class AnUntouchedSectionStoresNothingTests(_Section):

    def test_a_save_without_the_group_leaves_the_base_stats_byte_identical(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.type_in(char, TYPED)
                before = (self.rows(char), self.distribution(char))
                self.save(char, table_fields([1] * 6, [2] * 6) + [('choose_stats', 'choose_stats')])
                self.save(char, table_fields([1] * 6, [2] * 6), level=150)
                self.assertEqual(before, (self.rows(char), self.distribution(char)))

    def test_an_unknown_marker_or_an_options_marker_changes_nothing(self):
        char = self.create('retro')
        self.type_in(char, TYPED)
        before = (self.rows(char), self.distribution(char))
        self.save(char, [('setup_base_stats', 'scrolls'), ('setup_options', 'table'),
                         ('setup_options', 'points')] + OUT_OF_RANGE)
        self.assertEqual(before, (self.rows(char), self.distribution(char)))

    def test_the_distribution_group_alone_changes_only_the_box(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                rows = self.rows(char)
                self.save(char, DISTRIBUTION + table_fields([0] * 6, [9] * 6))
                self.assertEqual((rows, False), (self.rows(char), self.distribution(char)))
                self.save(char, DISTRIBUTION + [('choose_stats', 'choose_stats')])
                self.assertEqual((rows, True), (self.rows(char), self.distribution(char)))

    def test_the_table_group_without_rows_stores_nothing(self):
        char = self.create('dofus3')
        self.type_in(char, TYPED)
        before = self.rows(char)
        self.save(char, [('setup_base_stats', 'table'), ('setup_base_stats_row', 'abc')]
                  + table_fields([1] * 6, [2] * 6))
        self.assertEqual(before, self.rows(char))

    def test_the_table_group_alone_keeps_the_box(self):
        char = self.create('dofus2')
        self.save(char, TABLE + TYPED)
        self.assertTrue(self.distribution(char))
        self.assertEqual(37, CharBaseStats.objects.get(char_id=char.pk, stat='Vitality').scrolled_value)


class TheGroupStoresWhatInitBaseStatsStoresTests(_Section):

    def test_the_group_stores_what_initbasestats_post_stores_for_the_same_input(self):
        for version in VERSIONS:
            for fields in (TYPED, OUT_OF_RANGE):
                for distribute in (False, True):
                    with self.subTest(version=version, fields=fields[0], distribute=distribute):
                        page = self.create(version)
                        old = self.create(version)
                        extra = [('choose_stats', 'choose_stats')] if distribute else []
                        self.save(page, TABLE + DISTRIBUTION + list(fields) + extra)
                        self.type_in(old, fields, distribute)
                        self.assertEqual((self.values(old), self.distribution(old)),
                                         (self.values(page), self.distribution(page)))
                        self.assertEqual([row[0] for row in self.rows(page)],
                                         sorted(row[0] for row in self.rows(page)))

    def test_a_decimal_is_rounded_as_the_page_rounds_it_and_initbasestats_is_unchanged(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                page = self.create(version)
                old = self.create(version)
                self.save(page, TABLE + DECIMALS)
                self.type_in(old, DECIMALS)
                expected = {'Vitality': (339, 38), 'Wisdom': (2, 0), 'Strength': (100, 100),
                            'Intelligence': (12, 12), 'Chance': (8, 0), 'Agility': (1, 1)}
                stored = {stat: (total, scrolled) for stat, total, scrolled in self.values(page)}
                self.assertEqual(expected, stored)
                self.assertEqual({(0, 0)}, {(total, scrolled) for _s, total, scrolled in self.values(old)})

    def test_the_server_rounds_every_typed_text_as_the_script_does(self):
        texts = ['12.5', '12.49', '-2.5', '-0.5', '.5', '5.', '+7.5', ' 3 ', '', 'abc', '1e3', '0x10',
                 '-', '.', '1.2.3', '2999.5', '99999999999999999999.5']
        rounded = run_script(self, 'return %s.map(baseStatsWhole);' % json.dumps(texts))
        self.assertEqual(rounded, [section_whole(text) for text in texts])

    def test_a_row_changed_in_another_tab_survives_a_save_of_a_different_row(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.type_in(char, TYPED)
                loaded = section_data(self.edit_page(char))['values']
                self.type_in(char, fields_of(loaded, scrolled_wis=80, points_wis=20))
                self.save(char, [('setup_base_stats', 'table'), ('setup_base_stats_row', 'str')]
                          + fields_of(loaded, points_str=5))
                stored = {stat: (total, scrolled) for stat, total, scrolled in self.values(char)}
                self.assertEqual((100, 80), stored['Wisdom'])
                self.assertEqual((105, 100), stored['Strength'])
                self.assertEqual((337, 37), stored['Vitality'])

    def test_a_scroll_is_clamped_to_the_cap_of_each_version_and_a_total_to_3000(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.save(char, TABLE + table_fields([999] * 6, [5000, 2999, 2900, 0, -1, 1]))
                cap = max_scroll_for_version(version, 200)
                self.assertEqual(GAME_SCROLL_CAP[version], cap)
                stored = {stat: (total, scrolled) for stat, total, scrolled in self.values(char)}
                self.assertEqual({'Vitality': (3000, cap), 'Wisdom': (3000, cap),
                                  'Strength': (min(3000, 2900 + cap), cap), 'Intelligence': (cap, cap),
                                  'Chance': (cap, cap), 'Agility': (cap + 1, cap)}, stored)
                self.assertEqual(3000, MAX_TOTAL_VALUE)

    def test_touch_below_level_200_clamps_to_100(self):
        char = self.create('touch', level=150)
        self.save(char, TABLE + table_fields([150] * 6, [0] * 6), level=150)
        self.assertEqual({100}, {scrolled for _stat, _total, scrolled in self.values(char)})

    def test_a_level_raised_in_the_same_save_clamps_at_the_new_level(self):
        char = self.create('touch', level=150)
        self.save(char, TABLE + table_fields([150] * 6, [0] * 6), level=200)
        self.assertEqual({150}, {scrolled for _stat, _total, scrolled in self.values(char)})


class TheScrollButtonsGiveWhatTheWizardGivesTests(_Section):

    def posted_after(self, char, kind):
        data = section_data(self.edit_page(char))
        body = """
var data = %s;
var cap = baseStatsCap(data.scroll_caps, %d);
return baseStatsClamped(baseStatsScrolled(data.values, %s, cap, data.hundred), cap, data.total);
""" % (json.dumps(data), self.reload(char).level, json.dumps(kind))
        values = run_script(self, body)
        fields = []
        for key in KEYS:
            fields += [('scrolled_%s' % key, str(values['scrolled_%s' % key])),
                       ('points_%s' % key, str(values['points_%s' % key]))]
        return fields

    def check(self, version, level, kind, setup):
        page = self.create(version, level)
        wizard = self.create(version, level)
        for char in (page, wizard):
            setup(char)
        self.save(page, TABLE + self.posted_after(page, kind), level=level)
        response = self.post(version, '/wizardpost/%d/' % wizard.pk, [('scrolling', kind)])
        self.assertEqual(302, response.status_code)
        self.assertEqual(self.values(wizard), self.values(page))

    def test_the_three_scroll_buttons_store_what_wizardpost_fully_hundred_and_clean_store(self):
        for version in VERSIONS:
            kinds = ['fully', 'clean'] + (['hundred'] if max_scroll_for_version(version) > HUNDRED else [])
            for kind in kinds:
                with self.subTest(version=version, kind=kind):
                    self.check(version, 200, kind, lambda char: self.type_in(char, TYPED))

    def test_a_stored_scroll_above_the_cap_gives_what_the_wizard_gives(self):
        def above(char):
            CharBaseStats.objects.filter(char_id=char.pk).update(scrolled_value=150, total_value=400)
        for kind in ('fully', 'hundred', 'clean'):
            with self.subTest(kind=kind):
                self.check('touch', 150, kind, above)

    def test_a_build_without_rows_gives_what_the_wizard_gives(self):
        for kind in ('fully', 'clean'):
            with self.subTest(kind=kind):
                self.check('dofus3', 200, kind,
                           lambda char: CharBaseStats.objects.filter(char_id=char.pk).delete())


class CreationStoresTheTypedTableTests(_Section):

    def create_with(self, version, door, extra, level=200):
        char_class = sorted(classes_of(version))[0]
        fields = door_fields(door, char_class, level, one_element_box(version)) + list(extra)
        response = self.post(version, '/createproject/', fields)
        self.assertEqual(302, response.status_code)
        set_current_game_version(version)
        return response['Location'], Char.objects.filter(owner=self.owner).order_by('-id').first()

    def test_creation_without_distribution_stores_the_typed_values_and_skips_initbasestats(self):
        for version in VERSIONS:
            for door, path in (('optimize', '/tailoring/%d/'), ('wizard', '/project/%d/'),
                               ('byhand', '/solution/%d/')):
                for fields in (TYPED, OUT_OF_RANGE):
                    with self.subTest(version=version, door=door, fields=fields[0]):
                        location, char = self.create_with(
                            version, door, markers('points') + TABLE + list(fields))
                        self.assertNotIn('initbasestats', location)
                        self.assertNotIn('#characteristics', location)
                        self.assertIn(path % char.pk, location)
                        self.assertFalse(char.allow_points_distribution)
                        old = self.create(version)
                        self.type_in(old, fields)
                        self.assertEqual(self.values(old), self.values(char))

    def test_creation_with_distribution_ignores_a_posted_table(self):
        for version in VERSIONS:
            for scrolling in (None, 'clean', 'hundred'):
                with self.subTest(version=version, scrolling=scrolling):
                    chosen = [] if scrolling is None else markers('scrolls') + [('scrolling', scrolling)]
                    ticked = markers('points') + [('choose_stats', 'choose_stats')] + chosen
                    location, char = self.create_with(version, 'optimize', ticked + TABLE + TYPED)
                    today_location, today = self.create_with(version, 'optimize', ticked)
                    self.assertEqual(self.values(today), self.values(char))
                    self.assertEqual(today_location.replace(str(today.pk), 'N'),
                                     location.replace(str(char.pk), 'N'))
                    self.assertTrue(char.allow_points_distribution)

    def test_creation_without_the_table_still_opens_the_characteristics_section(self):
        location, char = self.create_with('dofus3', 'optimize', markers('points') + TYPED)
        self.assertTrue(location.endswith('/project/%d/#characteristics' % char.pk), location)
        self.assertEqual({(100, 100)}, {(total, scrolled) for _s, total, scrolled in self.values(char)})

    def test_the_creation_page_draws_the_section_hidden_without_a_distribution_box(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                set_current_game_version(version)
                path = '/setup/' if version == 'dofus3' else '/%s/setup/' % version
                html = self.client.get(path).content.decode('utf-8')
                start = html.rindex('<details', 0, SECTION.search(html).start())
                section = html[start:html.index('</details>', start)]
                self.assertRegex(section[:section.index('>')], r'\shidden[\s>=]|\shidden$')
                self.assertNotRegex(section, r'''name=["']?choose_stats''')
                self.assertNotIn('data-scroll', section)
                values = section_data(html)['values']
                self.assertEqual({max_scroll_for_version(version, 200)},
                                 {values['scrolled_%s' % key] for key in KEYS})
                self.assertIn('Unchecked, you place them yourself in Base Characteristics, below.', html)


class TheSectionScriptTests(_Section):

    def test_the_script_marks_only_the_changed_groups(self):
        result = run_script(self, """
var base = {choose_stats: true};
BASE_STATS.forEach(function(stat) { base['scrolled_' + stat] = 100; base['points_' + stat] = 0; });
var points = Object.assign({}, base, {points_agi: 3});
var box = Object.assign({}, base, {choose_stats: false});
var both = Object.assign({}, points, {choose_stats: false});
return [baseStatsGroups(base, base), baseStatsGroups(base, points), baseStatsGroups(base, box),
        baseStatsGroups(base, both)];
""")
        self.assertEqual([[], ['table'], ['distribution'], ['table', 'distribution']], result)

    def test_the_script_clamps_a_typed_value_as_the_server_stores_it(self):
        for version in VERSIONS:
            for fields in (OUT_OF_RANGE, DECIMALS):
                with self.subTest(version=version, fields=fields[0]):
                    self.clamps_as_stored(version, fields)

    def clamps_as_stored(self, version, fields):
        char = self.create(version)
        data = section_data(self.edit_page(char))
        values = {key: value for key, value in fields}
        clamped = run_script(self, """
var data = %s;
var cap = baseStatsCap(data.scroll_caps, 200);
return baseStatsClamped(%s, cap, data.total);
""" % (json.dumps(data), json.dumps(values)))
        self.save(char, TABLE + list(fields))
        stored = {stat: (total, scrolled) for stat, total, scrolled in self.values(char)}
        for name, key in STATS_NAMES:
            scrolled = clamped['scrolled_%s' % key]
            self.assertEqual(stored[name], (scrolled + clamped['points_%s' % key], scrolled))

    def test_the_points_left_follow_the_cost_tiers(self):
        result = run_script(self, """
var str = [0, 100, 200, 300, null, 0];
var vit = [0, null, 0, 0, 0, 0];
return [baseStatsUsed(str, 0, 150), baseStatsUsed(str, 30, 40), baseStatsUsed(vit, 0, 500),
        baseStatsPutPoints(str, 0, 0, 10, false), baseStatsPutPoints(str, 0, 100, 7, false),
        baseStatsPutPoints(str, 0, 0, 0, false), baseStatsPutPoints(str, 0, 100, 1, false),
        baseStatsPutPoints(str, 30, 70, 50, true)];
""")
        self.assertEqual([200, 40, 500, 10, 103, None, None, 95], result)


SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata', 'setup.js')

HARNESS = r"""
var window = {};
var readies = [];
var pendingCalls = 0;
function setChangesPendingStateEngine() { pendingCalls += 1; }
function gettext(text) { return text; }
function ngettext(one, many, count) { return count === 1 ? one : many; }
function interpolate(format, values) {
    return format.replace(/%s/g, function() { return String(values.shift()); });
}
function El(props) {
    var el = {value: '', checked: false, attrs: {}, classes: [], text: '', handlers: [], appended: [],
              hidden: false, open: false, disabled: false, readonly: false, inRoot: false};
    Object.keys(props || {}).forEach(function(key) { el[key] = props[key]; });
    el.getAttribute = function(name) { return name in el.attrs ? el.attrs[name] : null; };
    return el;
}
var ids = {};
var fields = {};
var root = El({edit: SETUP.edit});
ids.characteristics = root;
ids['characteristics-data'] = {textContent: JSON.stringify(SETUP.data)};
var badge = El({hidden: true});
var chosen = El({text: SETUP.summary});
var capText = El();
var level = El({value: String(SETUP.level)});
var klass = El({value: SETUP.char_class});
var radios = ['fully', 'hundred', 'clean'].map(function(kind) {
    return El({name: 'scrolling', value: kind, checked: kind === 'fully'});
});
var creationBox = El({name: 'choose_stats', checked: true});
var setupMore = El();
ids.points = El();
var scrollButtons = {};
['fully', 'hundred', 'clean'].forEach(function(kind) {
    scrollButtons[kind] = El({attrs: {'data-scroll': kind}, inRoot: true});
});
['vit', 'wis', 'str', 'int', 'cha', 'agi'].forEach(function(stat) {
    ['scrolled_', 'points_'].forEach(function(prefix) {
        fields[prefix + stat] = El({name: prefix + stat, inRoot: true,
                                    classes: [prefix === 'scrolled_' ? 'scrolled_input' : 'points_input']});
    });
    ids['total_' + stat] = El();
    ids['button-put-points-' + stat] = El({classes: ['put-points-button'], inRoot: true,
                                           id: 'button-put-points-' + stat});
});
var capRow = El();
if (SETUP.edit) {
    fields.choose_stats = El({name: 'choose_stats', inRoot: true});
    ['vit', 'wis', 'str', 'int', 'cha', 'agi'].forEach(function(stat) {
        fields['point_cap_' + stat] = El({name: 'point_cap_' + stat, inRoot: true});
    });
}
var document = {getElementById: function(id) { return ids[id] || null; }};

function J(list) {
    var obj = {length: list.length};
    obj.val = function(value) {
        if (!arguments.length) { return list.length ? String(list[0].value) : undefined; }
        list.forEach(function(el) { el.value = String(value); });
        return obj;
    };
    obj.prop = function(name, value) {
        if (arguments.length === 1) { return list.length ? list[0][name] : undefined; }
        list.forEach(function(el) { el[name] = value; });
        return obj;
    };
    obj.attr = function(name, value) {
        if (typeof name === 'object') {
            list.forEach(function(el) { Object.keys(name).forEach(function(k) { el.attrs[k] = name[k]; }); });
            return obj;
        }
        if (arguments.length === 1) { return list.length ? list[0].attrs[name] : undefined; }
        list.forEach(function(el) { el.attrs[name] = value; });
        return obj;
    };
    obj.text = function(value) {
        if (!arguments.length) { return list.length ? list[0].text : ''; }
        list.forEach(function(el) { el.text = String(value); });
        return obj;
    };
    obj.is = function(selector) { return selector === '[data-edit]' && list.length > 0 && !!list[0].edit; };
    obj.hasClass = function(name) { return list.length > 0 && list[0].classes.indexOf(name) >= 0; };
    obj.find = function(selector) { return J(list.length ? findIn(list[0], selector) : []); };
    obj.on = function(events, selector, fn) {
        if (fn === undefined) { fn = selector; selector = null; }
        list.forEach(function(el) { el.handlers.push({events: events.split(' '), selector: selector, fn: fn}); });
        return obj;
    };
    obj.remove = function() {
        root.appended = root.appended.filter(function(el) { return list.indexOf(el) < 0; });
        return obj;
    };
    obj.appendTo = function() {
        list.forEach(function(el) { root.appended.push(el); });
        return obj;
    };
    return obj;
}
function findIn(host, selector) {
    var name = /^\[name="(.+)"\]$/.exec(selector);
    if (host === root) {
        if (name) { return fields[name[1]] ? [fields[name[1]]] : []; }
        if (selector === '.setup-more-badge') { return [badge]; }
        if (selector === '.base-stats-chosen') { return [chosen]; }
        if (selector === '.base-stats-cap') { return [capText]; }
        if (selector === '.base-stats-point-caps') { return [capRow]; }
        if (selector === 'input.base-stats-group') { return root.appended.slice(); }
        return [];
    }
    if (host === setupMore) {
        if (selector === 'input[name="scrolling"]:checked') {
            return radios.filter(function(el) { return el.checked; });
        }
        if (selector === 'input[name="choose_stats"]') { return [creationBox]; }
    }
    return [];
}
function $(arg) {
    if (arg === document) { return {ready: function(fn) { readies.push(fn); }}; }
    if (typeof arg === 'string') {
        if (arg === '#input-char-level') { return J([level]); }
        if (arg === '#select-char-class') { return J([klass]); }
        if (arg === '#setup-more') { return J(SETUP.edit ? [] : [setupMore]); }
        if (arg.indexOf('<input') === 0) { return J([El({classes: ['base-stats-group']})]); }
        return J([]);
    }
    return J(arg ? [arg] : []);
}
$.each = function(collection, fn) {
    if (Array.isArray(collection)) {
        collection.forEach(function(value, i) { fn(i, value); });
    } else {
        Object.keys(collection).forEach(function(key) { fn(key, collection[key]); });
    }
};
$.extend = function(target) {
    for (var i = 1; i < arguments.length; i++) {
        for (var key in arguments[i]) { target[key] = arguments[i][key]; }
    }
    return target;
};
function matches(el, selector) {
    return selector.split(',').some(function(part) {
        part = part.trim();
        if (part === '[data-scroll]') { return el.getAttribute('data-scroll') !== null; }
        if (part === '.put-points-button') { return el.classes.indexOf('put-points-button') >= 0; }
        if (part === 'input.scrolled_input') { return el.classes.indexOf('scrolled_input') >= 0; }
        if (part === 'input.points_input') { return el.classes.indexOf('points_input') >= 0; }
        if (part === 'input[name^="point_cap_"]') { return (el.name || '').indexOf('point_cap_') === 0; }
        var name = /^input\[name="(.+)"\]$/.exec(part);
        return name !== null && el.name === name[1];
    });
}
function fire(el, type) {
    el.handlers.forEach(function(h) {
        if (!h.selector && h.events.indexOf(type) >= 0) { h.fn.call(el); }
    });
    [root, setupMore].forEach(function(host) {
        var owns = host === root ? el.inRoot : (el === creationBox || radios.indexOf(el) >= 0);
        host.handlers.forEach(function(h) {
            if (owns && h.selector && h.events.indexOf(type) >= 0 && matches(el, h.selector)) { h.fn.call(el); }
        });
    });
}
function type(name, value) {
    fields[name].value = String(value);
    fire(fields[name], 'input');
    fire(fields[name], 'change');
}
function setLevel(value) {
    level.value = String(value);
    fire(level, 'input');
    fire(level, 'change');
}
function markers() {
    return root.appended.map(function(el) { return [el.attrs.name, el.attrs.value]; });
}
function shown() {
    var values = {};
    Object.keys(fields).forEach(function(name) {
        if (name.indexOf('point_cap_') === 0) {
            values[name] = fields[name].value;
        } else if (name !== 'choose_stats') {
            values[name] = Number(fields[name].value);
        }
    });
    return values;
}
function start() {
    readies.filter(function(fn) { return String(fn).indexOf("'characteristics-data'") >= 0; })[0]();
}
"""


def drive(case, setup, body):
    node = shutil.which('node')
    if node is None:
        case.skipTest('node is not installed')
    source = io.open(SCRIPT, encoding='utf-8').read()
    program = '\n'.join(['var SETUP = %s;' % json.dumps(setup), HARNESS, source, 'start();',
                         'console.log(JSON.stringify((function() {%s})()));' % body])
    with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
        handle.write(program)
    try:
        done = subprocess.run([node, handle.name], capture_output=True, timeout=60)
    finally:
        os.unlink(handle.name)
    case.assertEqual(0, done.returncode, done.stderr.decode('utf-8', 'replace')[-800:])
    return json.loads(done.stdout.decode('utf-8'))


def marked(*rows):
    return [['setup_base_stats', 'table']] + [['setup_base_stats_row', row] for row in rows] if rows else []


class TheSectionControllerMarksOnlyChangedRowsTests(_Section):

    def setup_of(self, char, level=None):
        html = self.edit_page(char)
        char = self.reload(char)
        return {'edit': True, 'data': section_data(html), 'summary': '',
                'level': level or char.level, 'char_class': char.char_class}

    def test_the_baseline_is_taken_after_the_stored_values_are_written(self):
        char = self.create('dofus3')
        self.type_in(char, TYPED)
        setup = self.setup_of(char)
        result = drive(self, setup, 'return {markers: markers(), shown: shown(), badge: badge.hidden, '
                                    'pending: pendingCalls, box: fields.choose_stats.checked};')
        expected = dict(setup['data']['values'])
        box = expected.pop('choose_stats')
        self.assertEqual({'markers': [], 'shown': expected, 'badge': True, 'pending': 0, 'box': box}, result)

    def test_a_typed_row_is_marked_alone_and_unmarked_when_typed_back(self):
        char = self.create('dofus3')
        self.type_in(char, TYPED)
        result = drive(self, self.setup_of(char), """
type('points_str', 150);
var one = markers();
type('scrolled_cha', 20);
var two = markers();
type('points_str', 101);
type('scrolled_cha', 55);
return [one, two, markers(), badge.hidden];
""")
        self.assertEqual([marked('str'), marked('str', 'cha'), [], True], result)

    def test_the_box_alone_marks_only_the_distribution(self):
        char = self.create('dofus3')
        result = drive(self, self.setup_of(char), """
fields.choose_stats.checked = false;
fire(fields.choose_stats, 'change');
return markers();
""")
        self.assertEqual([['setup_base_stats', 'distribution']], result)

    def test_discard_and_a_save_answer_leave_no_marker(self):
        char = self.create('touch')
        self.type_in(char, TYPED)
        setup = self.setup_of(char)
        result = drive(self, setup, """
var stored = JSON.parse(JSON.stringify(SETUP.data.values));
type('scrolled_vit', 90);
window.setupBaseRestore({values: stored, summary: 'stored'});
var discarded = [markers(), shown().scrolled_vit, chosen.text];
type('scrolled_vit', 90);
window.setupBaseSending();
var answer = JSON.parse(JSON.stringify(stored));
answer.scrolled_vit = 90;
window.setupBaseRestore({values: answer, summary: 'saved'}, true);
return [discarded, [markers(), shown().scrolled_vit, chosen.text]];
""")
        self.assertEqual([[[], 37, 'stored'], [[], 90, 'saved']], result)

    def test_an_edit_made_during_a_save_is_kept_and_marked_alone(self):
        char = self.create('dofus3')
        self.type_in(char, TYPED)
        result = drive(self, self.setup_of(char), """
type('scrolled_vit', 90);
window.setupBaseSending();
type('points_agi', 10);
var answer = JSON.parse(JSON.stringify(SETUP.data.values));
answer.scrolled_vit = 90;
var before = pendingCalls;
window.setupBaseRestore({values: answer, summary: 'saved'}, true);
return [markers(), shown().points_agi, shown().scrolled_vit, pendingCalls > before];
""")
        self.assertEqual([marked('agi'), 10, 90, True], result)

    def test_a_decimal_is_shown_rounded(self):
        char = self.create('dofus3')
        result = drive(self, self.setup_of(char), """
fields.choose_stats.checked = false;
fire(fields.choose_stats, 'change');
type('points_vit', '12.5');
type('scrolled_wis', '40.4');
return [fields.points_vit.value, fields.scrolled_wis.value, markers()];
""")
        self.assertEqual(['13', '40', [['setup_base_stats', 'table'], ['setup_base_stats', 'distribution'],
                                       ['setup_base_stats_row', 'vit'], ['setup_base_stats_row', 'wis']]],
                         result)


class ALevelChangeClampsWhatItLowersTests(_Section):

    setup_of = TheSectionControllerMarksOnlyChangedRowsTests.setup_of

    def test_a_lower_cap_clamps_and_marks_only_the_rows_above_it_and_the_save_stores_them(self):
        char = self.create('touch')
        self.type_in(char, table_fields([150, 150, 40, 100, 0, 101], [10, 0, 5, 0, 0, 0]))
        result = drive(self, self.setup_of(char), """
setLevel(150);
var values = shown();
return {markers: markers(), values: values};
""")
        self.assertEqual(marked('vit', 'wis', 'agi'), result['markers'])
        self.assertEqual([100, 100, 40, 100, 0, 100], [result['values']['scrolled_%s' % k] for k in KEYS])
        posted = [tuple(pair) for pair in result['markers']] + fields_of(result['values'])
        self.save(char, posted, level=150)
        stored = {stat: (total, scrolled) for stat, total, scrolled in self.values(char)}
        self.assertEqual({'Vitality': (110, 100), 'Wisdom': (100, 100), 'Strength': (45, 40),
                          'Intelligence': (100, 100), 'Chance': (0, 0), 'Agility': (100, 100)}, stored)

    def test_a_level_change_with_no_row_above_the_cap_marks_nothing(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.type_in(char, TYPED)
                result = drive(self, self.setup_of(char), 'setLevel(120); setLevel(200); return markers();')
                self.assertEqual([], result)


class CreationPostsTheTableOnlyWhenTypedTests(_Section):

    create_with = CreationStoresTheTypedTableTests.create_with

    def setup_of(self, version):
        set_current_game_version(version)
        path = '/setup/' if version == 'dofus3' else '/%s/setup/' % version
        html = self.client.get(path).content.decode('utf-8')
        return {'edit': False, 'data': section_data(html), 'summary': '', 'level': 200,
                'char_class': sorted(classes_of(version))[0]}

    def test_an_untouched_table_posts_nothing_and_creation_keeps_the_detour(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                result = drive(self, self.setup_of(version), """
creationBox.checked = false;
fire(creationBox, 'change');
var opened = [root.hidden, root.open, markers()];
radios[0].checked = false;
radios[2].checked = true;
fire(radios[2], 'change');
return {opened: opened, markers: markers(), values: shown()};
""")
                self.assertEqual([False, True, []], result['opened'])
                self.assertEqual([], result['markers'])
                location, char = self.create_with(
                    version, 'optimize', markers('points') + markers('scrolls') + [('scrolling', 'clean')]
                    + fields_of(result['values']))
                self.assertTrue(location.endswith('/project/%d/#characteristics' % char.pk), location)
                self.assertEqual({(0, 0)}, {(total, scrolled) for _s, total, scrolled in self.values(char)})

    def test_a_typed_table_posts_the_table_and_creation_stores_it(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                result = drive(self, self.setup_of(version), """
creationBox.checked = false;
fire(creationBox, 'change');
type('points_str', 200);
type('scrolled_vit', 80);
var typed = markers();
creationBox.checked = true;
fire(creationBox, 'change');
var ticked = markers();
creationBox.checked = false;
fire(creationBox, 'change');
return {typed: typed, ticked: ticked, markers: markers(), values: shown()};
""")
                self.assertEqual([['setup_base_stats', 'table']], result['typed'])
                self.assertEqual([], result['ticked'])
                location, char = self.create_with(
                    version, 'optimize', markers('points') + [tuple(pair) for pair in result['markers']]
                    + fields_of(result['values']))
                self.assertIn('/tailoring/%d/' % char.pk, location)
                cap = max_scroll_for_version(version, 200)
                stored = {stat: (total, scrolled) for stat, total, scrolled in self.values(char)}
                self.assertEqual((80, 80), stored['Vitality'])
                self.assertEqual((cap + 200, cap), stored['Strength'])


class ThePlusButtonsSayWhatTheyAddTests(_Section):

    def test_each_plus_button_names_its_characteristic_on_the_details_page(self):
        char = self.create('dofus3')
        self.assertEqual('/project/%d/#characteristics' % char.pk,
                         self.client.get('/initbasestats/%d/' % char.pk)['Location'])
        html = self.edit_page(char)
        for name, key in STATS_NAMES:
            with self.subTest(stat=key):
                button = re.search(r'<input[^>]*button-put-points-%s[^>]*>' % key, html).group(0)
                self.assertRegex(button, '''aria-label=["']Characteristic points: %s["']''' % name)
