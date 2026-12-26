# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import re
from unittest import mock

from chardata import wakfu_page_turn, wakfu_solution_page
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution


class WakfuComparisonTests(ResultPageCase):
    def test_only_the_result_calculates_a_turn(self):
        other = make_char(self.owner)
        set_minimal_solution(other, make_solution(
            other, preset='damage_mixed_single', totals=dict(self.stored.totals, ap=12)))
        path = '/wakfu/compare_sets/%d/%d' % (self.char.id, other.id)
        build = wakfu_solution_page.build

        def full_page(*args, **kwargs):
            kwargs.pop('include_turn', None)
            return build(*args, **kwargs)

        def tables():
            return re.findall(r'<table class="wakfu-table wakfu-compare-.*?</table>',
                              self.text(path), re.S)

        with mock.patch.object(wakfu_solution_page, 'build', full_page):
            expected = tables()
        self.assertEqual(2, len(expected))
        with mock.patch.object(wakfu_page_turn, 'turn_of_set',
                               wraps=wakfu_page_turn.turn_of_set) as turn:
            self.assertEqual(expected, tables())
            turn.assert_not_called()
            self.text()
            turn.assert_called_once()
