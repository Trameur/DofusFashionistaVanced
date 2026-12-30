# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A line of one critical hit is in the singular and a line of minus one keeps its sign against the figure."""

from django.test import SimpleTestCase
from django.utils import translation

from chardata.node_for_tests import run_node
from chardata.solution_result import AttributeLine
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read


class LineOfOneTests(SimpleTestCase):

    def test_one_critical_hit_is_in_the_singular(self):
        for language, one, two in (('fr', '1 Coup critique', '2 Coups critiques'),
                                   ('es', '1 Golpe Cr\xedtico', '2 Golpes Cr\xedticos'),
                                   ('pt', '1 Golpe Cr\xedtico', '2 Golpes Cr\xedticos'),
                                   ('de', '1 Kritischer Treffer', '2 Kritische Treffer'),
                                   ('en', '1 Critical Hit', '2 Critical Hits')):
            with self.subTest(language=language), translation.override(language):
                self.assertEqual([one, two], [AttributeLine('ch', count, 'Critical Hits').text for count in (1, 2)])

    def test_a_sign_stays_against_its_figure(self):
        source = _function(_read('static', 'chardata', 'solution_popup.js'), 'normalizeStatLineText')
        self.assertEqual(['-1 Range', '+3 Range', '5 Range'], run_node(
            'eval(process.argv[1]); console.log(JSON.stringify(JSON.parse(process.argv[2]).map(normalizeStatLineText)))',
            source, ['-1 Range', '+3 Range', '5 Range']))
