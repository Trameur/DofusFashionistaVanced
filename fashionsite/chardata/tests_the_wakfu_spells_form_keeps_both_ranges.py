# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import re

from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution


class TheWakfuSpellsFormKeepsBothRangesTests(ResultPageCase):

    def setUp(self):
        super().setUp()
        self.mixed = make_char(self.owner, preset='damage_mixed_single')
        totals = {'ap': 9, 'mp': 4, 'wp': 6, 'dmg_in_percent': 50, 'melee_dmg': 300}
        set_minimal_solution(self.mixed, make_solution(
            self.mixed, preset='damage_mixed_single', totals=totals, sheet_totals=totals))

    def page(self, query='', char=None):
        return self.text(self.path('spells', char or self.mixed) + query)

    def ranges(self, html):
        """({range: whether it is selected}) of the form."""
        field = html[html.index('id="reach"'):]
        found = {}
        for option in re.findall(r'<option([^>]*)>', field[:field.index('</select>')]):
            key = re.search(r'value="?(\w*)', option).group(1)
            if key:
                found[key] = 'selected' in option
        return found

    def value(self, html):
        found = re.search(r'wakfu-turn-value"?><b>([\d,]+)</b>', html)
        return int(found.group(1).replace(',', '')) if found else None

    def test_the_form_of_a_build_of_both_ranges_opens_on_both(self):
        self.assertEqual({'melee': False, 'distance': False, 'mixed': True},
                         self.ranges(self.page()))

    def test_another_mastery_can_make_the_other_range_the_better_one(self):
        far = '&s_melee_dmg=0&s_ranged_dmg=900'
        self.assertIn('s_ranged_dmg', self.page())
        sent = '?goal=damage&element=fire&spells=all&reach='
        both = self.page(sent + 'mixed' + far)
        self.assertTrue(self.ranges(both)['mixed'])
        self.assertIn('Both ranges (Distance)', both)
        self.assertIn('Both ranges (Melee)', self.page())
        self.assertEqual(self.value(self.page(sent + 'distance' + far)), self.value(both))
        self.assertGreater(self.value(both), self.value(self.page(sent + 'melee' + far)))

    def test_the_other_goals_take_the_better_range_too(self):
        cra = make_char(self.owner, class_id=7,
                        preset='damage_mixed_single')
        sent = '?goal=heal&element=fire&spells=all&s_ranged_dmg=900&reach='
        found = {one: self.value(self.page(sent + one, cra))
                 for one in ('melee', 'distance', 'mixed')}
        self.assertTrue(found['mixed'])
        self.assertEqual(max(found['melee'] or 0, found['distance'] or 0), found['mixed'])

    def test_a_build_of_one_range_is_not_offered_both(self):
        self.assertEqual({'melee': True, 'distance': False}, self.ranges(self.page('', self.char)))
