"""The Wakfu solver never offers a sublimation that sets the elemental masteries to 0."""
from chardata.wakfu_invented_sublimation_model import SublimationModelCase, state
from django.test import SimpleTestCase
from fashionistapulp import wakfu_sublimations

try:
    from fashionistapulp import wakfu_special_items as live
except ImportError:
    live = None

CHAOS = 7878


class AStateThatZeroesTheMasteriesTests(SublimationModelCase):
    def epic_worn(self, uncounted):
        entry = state(lines=[('A', 'ferocity', 0, 50, ())])
        entry['uncounted'] = uncounted
        self.invent({7: entry}, {141: (7, 1, 'epic', ())})
        _build, worn = self.sublimate({'ferocity': 1, 'hp': 0.001})
        return [row[0] for row in (worn.specials or {}).values()]

    def test_it_is_left_out_although_its_line_is_the_best(self):
        self.assertEqual([], self.epic_worn([('I', 560, 'a560: action 560 is not a stat')]))

    def test_another_uncounted_part_does_not_leave_it_out(self):
        self.assertEqual([141], self.epic_worn([('I', 421, 'a421: action 421 is not a stat')]))


class TheLiveStatesThatZeroTheMasteriesTests(SimpleTestCase):
    def test_chaos_is_the_only_one_a_sublimation_gives(self):
        if live is None:
            self.skipTest('no wakfu_special_items.py')
        given = {row[0] for row in live.SUBLIMATIONS.values()}
        self.assertEqual({CHAOS}, {one for one in given
                                   if wakfu_sublimations.zeroes_masteries(live.STATES[one])})
