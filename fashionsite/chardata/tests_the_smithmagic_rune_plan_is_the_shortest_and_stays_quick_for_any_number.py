# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The rune plan of the smithmagic workbench is the shortest one and a very large goal does not freeze the page."""
import re

from django.template.loader import get_template
from django.test import SimpleTestCase, TestCase

from chardata.forgemagie_data import get_fm_stats
from chardata.smithmagic_script_for_tests import run_on_smithmagic
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script

VERSIONS = ('dofus3', 'dofus2', 'touch', 'retro')
EXHAUSTIVE = """
function shortest(bonuses, delta) {
    var best = null;
    (function walk(index, left, total) {
        if (left <= 0 || index === bonuses.length - 1) {
            total += left > 0 ? Math.ceil(left / bonuses[index]) : 0;
            var over = left > 0 ? Math.ceil(left / bonuses[index]) * bonuses[index] - left : -left;
            var found = [over > delta ? 1 : 0, total, over];
            if (!best || found[0] < best[0] || (found[0] === best[0] && (found[1] < best[1] ||
                    (found[1] === best[1] && found[2] < best[2])))) best = found;
            return;
        }
        for (var count = 0; count <= Math.ceil(left / bonuses[index]); count++) {
            walk(index + 1, left - count * bonuses[index], total + count);
        }
    })(0, delta, 0);
    return best;
}
"""


class TheSmithmagicRunePlanTests(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        source = get_template('chardata/forgemagie.html').template.source.replace('\r\n', '\n')
        cls.plan = re.search(r'\n        function runePlan\(.*?\n        }\n', source, re.S).group(0)

    def test_the_plan_is_the_shortest_for_every_family_of_runes(self):
        families = sorted({tuple(sorted((bonus for _tier, bonus in stat['tiers']), reverse=True))
                           for version in VERSIONS for stat in get_fm_stats(version).values() if stat['tiers']})
        self.assertGreater(len(families), 5)
        self.assertEqual([], run_script(self, EXHAUSTIVE + self.plan + """
            var wrong = [];
            %s.forEach(function (bonuses) {
                var info = {tiers: bonuses.map(function (bonus) { return {bonus: bonus}; })};
                for (var delta = 1; delta <= 260; delta++) {
                    var total = 0, covered = 0;
                    runePlan(info, delta).forEach(function (entry) {
                        total += entry.count; covered += entry.count * entry.tier.bonus; });
                    var best = shortest(bonuses, delta);
                    if (total !== best[1] || covered - delta !== best[2]) wrong.push([bonuses, delta]);
                }
            });
            return wrong;""" % [list(family) for family in families]))


class AVeryLargeSmithmagicGoalTests(TestCase):

    def test_a_goal_of_a_billion_is_planned_at_once(self):
        page = self.client.get('/forgemagie/').content.decode('utf-8')
        shown = run_on_smithmagic(page, """
            type($('fm-rows').querySelectorAll('input')[1], 1000000000);
            return $('fm-rows').querySelector('.fm-cell-runes').textContent;
        """, timeout=20)
        self.assertEqual('19999995', shown.split('×')[0])
