import time
from unittest import mock

from chardata import wakfu_search
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution import MEMORY, with_earlier
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution, pieces


class ARememberedWakfuSetTests(ResultPageCase):
    def test_a_longer_search_hands_no_earlier_set_to_the_builds_that_ask_the_same(self):
        facts = {'settled': False, 'damage_floor': 0.1}
        stored = make_solution(self.char, damage=950, damage_top=1000, value=5.0,
                               pushed_out=1, **facts)
        stored.earlier = with_earlier(make_solution(self.char, item_per_slot=pieces(50)),
                                      {'runes': 'of this player'})
        set_minimal_solution(self.char, stored)
        lesser = make_solution(self.char, damage=1050, damage_top=1050, value=4.9, **facts)
        with mock.patch.object(wakfu_search.Search, 'run', return_value=lesser):
            self.client.post(self.path('continuesearch'))
        self.assertEqual((stored.earlier, 1), (self.held().earlier, self.held().pushed_out))
        given = wakfu_search.search(wakfu_search.Search(self.char), time.monotonic() + 1000)
        self.assertEqual((950, 1050), (given.damage, given.damage_top))
        self.assertEqual((None, None), (given.earlier, given.pushed_out))
        self.assertIsNone(MEMORY.get(stored.key).earlier)
