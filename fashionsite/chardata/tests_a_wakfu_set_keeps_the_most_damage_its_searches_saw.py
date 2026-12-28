import time
from unittest import mock

from chardata import wakfu_search
from chardata.models import SolutionMemory
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution import MEMORY, with_earlier
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution, pieces

FAR = 1000


class AWakfuSetKeepsTheMostDamageItsSearchesSawTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.key = wakfu_search.Search(self.char).key

    def set_of(self, damage, top, value, **facts):
        return make_solution(self.char, **{
            'settled': False, 'damage': damage, 'damage_top': top, 'damage_floor': 0.1,
            'value': value, 'item_per_slot': pieces(value * 10), **facts})

    def finding(self, *script):
        """Each run gives the next set, with the higher of its top and the one handed over."""
        script = list(script)

        def run(_asked, _deadline, longest=None, point=None, damage_top=None):
            found = script.pop(0)
            found.damage_top = max(found.damage_top, damage_top or 0)
            return found
        return mock.patch.object(wakfu_search.Search, 'run', run)

    def test_a_set_under_the_floor_of_a_losing_search_never_takes_its_place(self):
        stored = self.set_of(950, 1000, 5.0)
        set_minimal_solution(self.char, stored)
        with self.finding(self.set_of(1050, 1050, 4.9), self.set_of(910, 910, 5.1)):
            for _search in range(2):
                response = self.client.post(self.path('continuesearch'))
                self.assertIn('no_better', response['Location'])
                held = self.held()
                self.assertEqual((stored.item_per_slot, 950, 1050),
                                 (held.item_per_slot, held.damage, held.damage_top))
        self.assertEqual((950, 1050), (MEMORY.get(self.key).damage,
                                       MEMORY.get(self.key).damage_top))

    def test_the_earlier_sets_stay_with_a_set_whose_top_rises(self):
        stored = self.set_of(950, 1000, 5.0)
        stored.earlier = with_earlier(self.set_of(900, 900, 4.0))
        set_minimal_solution(self.char, stored)
        with self.finding(self.set_of(1050, 1050, 4.9)):
            self.client.post(self.path('continuesearch'))
        self.assertEqual((1050, stored.earlier), (self.held().damage_top, self.held().earlier))

    def test_a_search_that_sees_no_more_damage_leaves_the_stored_set_as_it_is(self):
        stored = self.set_of(950, 1000, 5.0)
        with self.finding(self.set_of(990, 990, 4.9)):
            found, better = wakfu_search.search_on(
                wakfu_search.Search(self.char), stored, time.monotonic() + FAR)
        self.assertIs(stored, found)
        self.assertFalse(better)
        self.assertIsNone(MEMORY.get(self.key))

    def test_the_set_a_search_keeps_has_the_highest_top_of_both(self):
        for found, kept in ((self.set_of(1050, 1050, 4.9), 950), (self.set_of(960, 960, 5.5), 960),
                            (self.set_of(1050, 1050, 5.5), 1050)):
            for scale in (1, 2):
                with self.subTest(kept=kept, scale=scale):
                    SolutionMemory.objects.all().delete()
                    MEMORY.keep_better(self.key, self.set_of(950, 1000, 5.0))
                    script = (found,) if scale == 1 else (found, self.set_of(900, 900, 1.0))
                    with self.finding(*script):
                        given = wakfu_search.search(
                            wakfu_search.Search(self.char), time.monotonic() + FAR,
                            fresh=scale == 1, scale=scale)
                    top = max(1000, found.damage_top)
                    self.assertEqual((kept, top), (given.damage, given.damage_top))
                    held = MEMORY.get(self.key)
                    self.assertEqual((kept, top, scale), (held.damage, held.damage_top, held.scale))
