from chardata.tests_a_wakfu_line_under_one_of_several_conditions_is_counted import (
    SUM, one_of, over, passive)
from chardata.wakfu_invented_sublimation_model import SublimationModelCase, state

ODD, SCROLL = 7, 130
FAR = over('wp', 10 ** 6)


def exactly(key, bound):
    return SUM, ((key, 1),), '==', bound


def odd(most=40):
    return one_of(*((exactly('ap', number),) for number in range(1, most, 2)))


class ABonusForOneOfSeveralTotalsTests(SublimationModelCase):
    def gain(self, worn):
        return worn.totals['ferocity'] - worn.sheet_totals['ferocity']

    def odd_points(self, weights, minimums=None, **parts):
        parts = parts or {'lines': [('B', 'ferocity', 60, 0, (0,))]}
        self.invent({ODD: state(conditions=[odd()], family='B', **parts)},
                    {SCROLL: (ODD, 1, 'epic', ())})
        build, worn = self.sublimate(weights, **({'minimums': minimums} if minimums else {}))
        self.assert_objective_is_read_back(build, worn)
        self.assertEqual([], self.rules_broken(worn))
        self.assertEqual([], [note for note in build.notes if 'not read' in note])
        return worn

    def test_the_set_moves_to_an_odd_total_when_the_bonus_is_worth_it(self):
        worn = self.odd_points({'hp': 1, 'ferocity': 1000})
        self.assertEqual([SCROLL], [row[0] for row in worn.specials.values()])
        self.assertEqual((1, 60), (worn.sheet_totals['ap'] % 2, self.gain(worn)))

    def test_a_share_of_the_level_behind_the_list_is_counted(self):
        worn = self.odd_points({'hp': 1, 'ferocity': 1000}, shares=[('B', 'ferocity', 50, 0, (0,))])
        self.assertEqual(1, worn.sheet_totals['ap'] % 2)
        self.assertLess(0, self.gain(worn))

    def test_two_alternatives_that_hold_together_give_the_line_once(self):
        self.invent(passives={1: passive(
            lines=[('B', 'ferocity', 30, 0, (0,))],
            conditions=[one_of((over('ap', 0), over('mp', 0)), (over('ap', 1), over('hp', 0)),
                               (FAR,))])})
        build, worn = self.sublimate({'ferocity': 1}, sublimations=None, passives='solve')
        self.assertEqual(([1], 30), (worn.passives, self.gain(worn)))
        self.assert_objective_is_read_back(build, worn)

    def test_a_list_that_holds_nowhere_gives_nothing(self):
        self.invent(passives={1: passive(
            lines=[('A', 'ferocity', 10, 0, ()), ('B', 'ferocity', 30, 0, (0,))],
            conditions=[one_of((over('ap', 0), FAR), (over('mp', 0), FAR))])})
        build, worn = self.sublimate({'ferocity': 1}, sublimations=None, passives='solve')
        self.assertEqual(([1], 10), (worn.passives, self.gain(worn)))
        self.assert_objective_is_read_back(build, worn)

    def test_a_penalty_behind_such_a_list_is_paid(self):
        self.invent(passives={1: passive(
            lines=[('A', 'ferocity', 30, 0, ()), ('B', 'ferocity', -20, 0, (0,))],
            conditions=[one_of((over('ap', 0), over('mp', 0)), (FAR,))])})
        build, worn = self.sublimate({'ferocity': 1}, sublimations=None, passives='solve')
        self.assertEqual(([1], 10), (worn.passives, self.gain(worn)))
        self.assert_objective_is_read_back(build, worn)
