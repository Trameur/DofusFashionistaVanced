# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A smithmagic session advises a rune for a goal thousands of points away, in little time."""
from django.test import TestCase

from chardata.smithmagic_script_for_tests import run_on_smithmagic
from chardata.tests_a_malus_line_is_planned_on_the_smithmagic_page import piece

ADVICE = """
    type($('fm-rows').children[0].querySelectorAll('input')[0], FROM);
    var started = Date.now();
    $('fm-sim-start').click();
    return [$('fm-sim-suggestion').textContent, Date.now() - started];
"""


class AGoalThousandsOfPointsAwayTests(TestCase):

    def advice(self, start, path, best, worst):
        return run_on_smithmagic(self.client.get(path).content.decode('utf-8'), ADVICE.replace('FROM', str(start)),
                                 item=piece(('vit', best, worst)))

    def test_a_piece_with_ten_thousand_points_to_gain_gets_a_rune(self):
        said, spent = self.advice(10000, '/retro/forgemagie/', 19998, 10000)
        self.assertIn('Vi', said)
        self.assertLess(spent, 3000)

    def test_a_roll_typed_millions_of_points_low_does_not_hold_the_page(self):
        said, spent = self.advice(-5000000, '/forgemagie/', 300, 201)
        self.assertIn('Vi', said)
        self.assertLess(spent, 3000)
