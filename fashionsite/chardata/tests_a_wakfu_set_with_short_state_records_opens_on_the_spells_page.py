# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution


class AWakfuSetWithShortStateRecordsOpensOnTheSpellsPageTests(ResultPageCase):
    LUNATIC = 7254

    def test_the_spells_page_opens_as_the_page_of_the_build_does(self):
        set_minimal_solution(self.char, make_solution(
            self.char, states=((('state', self.LUNATIC), 1, 1, 1),)))
        for page in ('solution', 'spells'):
            with self.subTest(page=page):
                self.text(self.path(page))

    def test_it_opens_with_other_stats_too(self):
        set_minimal_solution(self.char, make_solution(
            self.char, states=((('state', self.LUNATIC), 1, 1, 1),)))
        self.text(self.path('spells') + '?goal=damage&element=fire&reach=melee&s_ap=11')
