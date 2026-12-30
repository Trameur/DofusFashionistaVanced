# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The closest set of a failed Wakfu search is laid out in the columns of the result page."""
import re

from chardata import wakfu_search
from chardata.tests_the_setup_stylesheet_support import read_css
from chardata.wakfu_solution import CLOSEST, MEMORY
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution


class ClosestSetColumnsTests(ResultPageCase):

    def around_the_pieces(self, page):
        """The class lists of the tags still open where the pieces start."""
        opened = []
        for closing, tag, attrs in re.findall(
                r'<(/?)(div|section)\b([^>]*)>', page.split('id="slot-HEAD"')[0].split(
                    'id=slot-HEAD')[0]):
            if closing:
                opened.pop()
            else:
                found = re.search(r'class=(?:"([^"]*)"|(\S+))', attrs)
                opened.append((found.group(1) or found.group(2)).split() if found else [])
        return [name for names in opened for name in names]

    def test_both_pages_put_the_pieces_in_the_box_the_columns_measure(self):
        self.assertRegex(read_css('wakfu-solution.css'),
                         r'@container wakfu-pieces \(min-width: 400px\) \{\s*\.wakfu-gear \{')
        self.assertIn('wakfu-pieces', self.around_the_pieces(self.text()))
        self.char = make_char(self.owner, minimums={'ap': 16})
        with self.solving(wakfu_search.NoSet(wakfu_search.INFEASIBLE)):
            self.client.get(self.path('fashion'))
        near = make_solution(self.char, origin=CLOSEST, shortfalls=(('ap', 16, 11),))
        MEMORY.keep_better(near.key, near, CLOSEST)
        self.assertIn('wakfu-pieces',
                      self.around_the_pieces(self.text(self.path('infeasible'))))
