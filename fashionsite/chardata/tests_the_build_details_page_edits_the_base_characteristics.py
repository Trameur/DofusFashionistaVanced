# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Base characteristics section of the build details page and of /setup/ stores the table as /initbasestats/ does, only when the player changed it."""
import json
import re

from chardata.base_stats_view import MAX_TOTAL_VALUE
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
TABLE = [('setup_base_stats', 'table')]
DISTRIBUTION = [('setup_base_stats', 'distribution')]
# The game's scroll cap at level 200, as the design measured it
GAME_SCROLL_CAP = {'dofus3': 100, 'beta': 100, 'dofus2': 100, 'touch': 150, 'retro': 101}
SECTION = re.compile(r'''id=["']?characteristics["'\s>]''')


def table_fields(scrolled, points):
    fields = []
    for key, scroll, point in zip(KEYS, scrolled, points):
        fields += [('scrolled_%s' % key, str(scroll)), ('points_%s' % key, str(point))]
    return fields


TYPED = table_fields([37, 0, 100, 12, 55, 3], [300, 0, 101, 7, 0, 250])
OUT_OF_RANGE = table_fields([999, -5, 'abc', 100, 40, 2], [5000, 10, -3, '', 2999, '12.5'])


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
        self.assertIn('Scrolled: 37 / 0 / 100 / 12 / 55 / 3', summary)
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
            for door, path in (('optimize', '/tailoring/%d/'), ('wizard', '/wizard/%d/'),
                               ('byhand', '/solution/%d/')):
                for fields in (TYPED, OUT_OF_RANGE):
                    with self.subTest(version=version, door=door, fields=fields[0]):
                        location, char = self.create_with(
                            version, door, markers('points') + TABLE + list(fields))
                        self.assertNotIn('initbasestats', location)
                        self.assertIn(path % char.pk, location)
                        self.assertFalse(char.allow_points_distribution)
                        old = self.create(version)
                        self.type_in(old, fields)
                        self.assertEqual(self.values(old), self.values(char))

    def test_creation_with_distribution_stores_what_it_stores_today(self):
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

    def test_creation_without_the_table_still_opens_the_characteristics_page(self):
        location, char = self.create_with('dofus3', 'optimize', markers('points') + TYPED)
        self.assertIn('/initbasestats/%d/' % char.pk, location)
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
            with self.subTest(version=version):
                char = self.create(version)
                data = section_data(self.edit_page(char))
                values = {key: value for key, value in OUT_OF_RANGE}
                clamped = run_script(self, """
var data = %s;
var cap = baseStatsCap(data.scroll_caps, 200);
return baseStatsClamped(%s, cap, data.total);
""" % (json.dumps(data), json.dumps(values)))
                self.save(char, TABLE + OUT_OF_RANGE)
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
