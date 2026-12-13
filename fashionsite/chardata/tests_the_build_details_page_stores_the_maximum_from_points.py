# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Base characteristics section stores the maximum from points per characteristic, draws it back, and hands it to the solver only while the points are distributed."""

import re

from chardata.base_stats_view import point_caps, solver_point_caps
from chardata import tests_the_build_details_page_edits_the_base_characteristics as base_section
from chardata.tests_the_build_details_page_edits_the_base_characteristics import (
    KEYS, _Section, drive, section_data)

CAPS = [('setup_base_stats', 'point_caps')]


def cap_fields(**caps):
    return [('point_cap_%s' % key, str(caps.get(key, ''))) for key in KEYS]


class TheCapsRoundTripTests(_Section):

    def test_a_new_build_has_no_cap(self):
        char = self.create('dofus3')
        self.assertEqual({}, point_caps(self.reload(char)))
        values = section_data(self.edit_page(char))['values']
        self.assertEqual([''] * len(KEYS), [values['point_cap_%s' % key] for key in KEYS])

    def test_the_saved_caps_come_back_on_the_page_on_every_version(self):
        for version in ('dofus3', 'beta', 'dofus2', 'retro', 'touch'):
            with self.subTest(version=version):
                char = self.create(version)
                self.save(char, CAPS + cap_fields(agi=200, vit='12.6', wis='abc', str=-5))
                self.assertEqual({'agi': 200, 'vit': 13, 'str': 0}, point_caps(self.reload(char)))
                html = self.edit_page(char)
                values = section_data(html)['values']
                self.assertEqual('200', values['point_cap_agi'])
                self.assertEqual('', values['point_cap_wis'])
                self.assertTrue(re.search(r'name=["\']?point_cap_agi', html))

    def test_caps_posted_without_their_marker_are_not_stored(self):
        char = self.create('dofus3')
        self.save(char, cap_fields(agi=200))
        self.assertEqual({}, point_caps(self.reload(char)))

    def test_emptying_the_fields_removes_the_caps(self):
        char = self.create('dofus3')
        self.save(char, CAPS + cap_fields(agi=200))
        self.save(char, CAPS + cap_fields())
        self.assertEqual({}, point_caps(self.reload(char)))

    def test_the_caps_keep_the_other_options(self):
        char = self.create('dofus3')
        before = dict(self.options(char))
        self.save(char, CAPS + cap_fields(agi=200))
        after = self.options(char)
        self.assertEqual({'agi': 200}, after.pop('point_caps'))
        self.assertEqual(before, after)

    def test_the_folded_section_names_the_caps(self):
        char = self.create('dofus3')
        self.save(char, CAPS + cap_fields(agi=200))
        self.assertIn('Automatic (Maximum from points: Agility 200)', self.state(char)['base']['summary'])

    def test_the_solver_gets_the_caps_only_while_the_points_are_distributed(self):
        char = self.create('dofus3')
        self.save(char, CAPS + cap_fields(agi=200))
        self.assertEqual({'agi': 200}, solver_point_caps(self.reload(char)))
        self.save(char, [('setup_base_stats', 'distribution')])
        char = self.reload(char)
        self.assertFalse(char.allow_points_distribution)
        self.assertEqual({}, solver_point_caps(char))
        self.assertEqual({'agi': 200}, point_caps(char))


class TheSectionControllerMarksTheCapsAloneTests(_Section):

    setup_of = base_section.TheSectionControllerMarksOnlyChangedRowsTests.setup_of

    def test_a_typed_cap_marks_only_the_caps_and_typing_it_back_unmarks_them(self):
        char = self.create('dofus3')
        result = drive(self, self.setup_of(char), """
type('point_cap_agi', '199.6');
var one = [markers(), fields.point_cap_agi.value, pendingCalls > 0];
type('point_cap_agi', '');
return [one, markers()];
""")
        self.assertEqual([[[['setup_base_stats', 'point_caps']], '200', True], []], result)

    def test_the_caps_row_hides_while_the_player_places_the_points(self):
        char = self.create('dofus3')
        result = drive(self, self.setup_of(char), """
var shownFirst = !capRow.hidden;
fields.choose_stats.checked = false;
fire(fields.choose_stats, 'change');
return [shownFirst, capRow.hidden];
""")
        self.assertEqual([True, True], result)
