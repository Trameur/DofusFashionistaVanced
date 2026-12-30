# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The smithmagic page announces a throw, names the stats of a one percent goal and shows a locked button as locked."""

from django.test import TestCase

from chardata.smithmagic_script_for_tests import run_on_smithmagic
from chardata.tests_a_malus_line_is_planned_on_the_smithmagic_page import CELLS, CURSED
from chardata.tests_the_setup_stylesheet_support import stylesheet


class SmithmagicPageTests(TestCase):

    def run_page(self, body, path='/forgemagie/', **options):
        return run_on_smithmagic(self.client.get(path).content.decode('utf-8'), CELLS + body, **options)

    def test_a_throw_is_said_in_a_polite_region_out_of_the_flow(self):
        page = self.client.get('/forgemagie/').content.decode('utf-8')
        self.assertRegex(page, r'<span class="?fm-said"? id="?fm-sim-said"? role="?status"?>')
        self.assertIn('absolute', [rule['declarations']['position'][0] for rule in stylesheet('forgemagie.css')
                                   if '.fm-said' in rule['selectors']])
        before, first, second = self.run_page("""
            $('fm-sim-start').click();
            var said = [$('fm-sim-said').textContent];
            throwRune('vit', 0, 'sc'); said.push($('fm-sim-said').textContent);
            throwRune('vit', 0, 'ec'); said.push($('fm-sim-said').textContent);
            return said;""")
        self.assertEqual('', before)
        self.assertTrue(first.startswith('SC - critical success, '), first)
        self.assertTrue(second.startswith('EC - critical failure, '), second)

    def test_the_same_throw_twice_is_said_twice(self):
        first, second = self.run_page("""
            $('fm-sim-start').click();
            throwRune('vit', 0, 'sc'); var first = $('fm-sim-said').textContent;
            throwRune('vit', 0, 'sc'); return [first, $('fm-sim-said').textContent];""")
        self.assertNotEqual(first, second)
        self.assertEqual(first, second.strip('\xa0'))

    def test_the_one_percent_warning_names_the_malus_that_causes_it(self):
        lines = self.run_page('type(field(2, 1), -1); return verdict();', item=CURSED)
        self.assertTrue(lines[-1].endswith(': ap.'), lines)

    def test_a_locked_button_is_faded(self):
        faded = [rule['declarations']['opacity'][0] for rule in stylesheet('forgemagie.css')
                 if any('button:disabled' in selector for selector in rule['selectors'])]
        self.assertEqual(['.5'], faded)
