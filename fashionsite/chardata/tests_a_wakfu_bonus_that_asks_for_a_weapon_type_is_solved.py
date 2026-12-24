from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import (
    GREAT, GREATSWORD, SHIELD, SHIELD_A, SWORD_A)
from chardata.wakfu_invented_sublimation_model import SublimationModelCase, state

WIELD, SCROLL = 7, 130
WEIGHTS = {'ap': 1000, 'hp': 1}


class ABonusThatAsksForAWeaponTypeTests(SublimationModelCase):
    def wield(self, operator, types, forbidden=(), **parts):
        parts = parts or {'lines': [('B', 'ap', 2, 0, (0,))]}
        self.invent({WIELD: state(conditions=[('HasWeaponType', None, operator, types)],
                                  family='B', **parts)},
                    {SCROLL: (WIELD, 1, 'epic', ())})
        return self.sublimate(WEIGHTS, forbidden=forbidden)

    def assert_bonus(self, worn, points):
        self.assertEqual(worn.sheet_totals['ap'] + points, worn.totals['ap'])

    def test_a_bonus_for_a_two_handed_weapon_is_taken_with_one(self):
        build, worn = self.wield('==', (GREATSWORD,))
        self.assertEqual([SCROLL], [row[0] for row in worn.specials.values()])
        self.assertEqual(GREAT, worn['FIRST_WEAPON'].id)
        self.assert_bonus(worn, 2)
        self.assert_objective_is_read_back(build, worn)
        self.assertEqual([], self.rules_broken(worn))

    def test_the_bonus_is_worth_changing_weapon_for(self):
        build, worn = self.wield('!=', (GREATSWORD,))
        self.assertEqual(SWORD_A, worn['FIRST_WEAPON'].id)
        self.assertTrue(worn.specials)
        self.assert_bonus(worn, 2)
        self.assert_objective_is_read_back(build, worn)

    def test_without_that_weapon_the_bonus_counts_for_nothing(self):
        build, worn = self.wield('==', (GREATSWORD,), forbidden=(GREAT,))
        self.assert_bonus(worn, 0)
        self.assert_objective_is_read_back(build, worn)

    def test_a_second_hand_type_is_read_in_the_second_hand(self):
        build, worn = self.wield('==', (SHIELD,))
        self.assertEqual(SHIELD_A, worn['SECOND_WEAPON'].id)
        self.assert_bonus(worn, 2)
        self.assert_objective_is_read_back(build, worn)

    def test_a_share_of_the_level_behind_a_weapon_type_is_counted(self):
        build, worn = self.wield('!=', (GREATSWORD, SHIELD),
                                 shares=[('B', 'ap', 0, 2, (0,))])
        self.assertNotIn('SECOND_WEAPON', worn)
        self.assert_bonus(worn, 2)
        self.assert_objective_is_read_back(build, worn)
