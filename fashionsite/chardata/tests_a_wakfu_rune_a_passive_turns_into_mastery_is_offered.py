from chardata.tests_wakfu_runes_enter_every_total_and_gate import DODGE, MELEE, TACKLE
from chardata.wakfu_invented_sublimation_model import ALPHA, SublimationModelCase

LOCKER, FAST = 701, 702


def passive(name, **fields):
    return {'name': name, 'breed': ALPHA, 'unlock': 1, 'family': 'C', 'lines': [], 'shares': [],
            'conditions': [], 'conversions': [], 'uncounted': [], 'placed': (),
            'first_turn': False, 'lowered': (), **fields}


class ARuneAPassiveTurnsIntoMasteryTests(SublimationModelCase):
    def solved(self, weights, passives):
        self.invent(passives=passives)
        build, worn = self.sublimate(weights, sublimations=None, passives='solve',
                                     runes='optimistic')
        self.assertEqual([], self.rules_broken(worn))
        self.assert_objective_is_read_back(build, worn)
        offered = {ident for _place, ident, _band in build._rune_columns}
        return worn, {socket.rune for socket in self.socket_values(worn)}, offered

    def test_lock_runes_are_worn_when_the_passive_makes_them_worth_more_than_mastery(self):
        locker = passive('Locker', conversions=[('tackle', 'melee_dmg', 2, 0, 1, (), 4)])
        worn, runes, _offered = self.solved({'melee_dmg': 1}, {LOCKER: locker})
        self.assertEqual([LOCKER], worn.passives)
        self.assertIn(TACKLE, runes)

    def test_dodge_runes_open_the_passive_that_asks_for_dodge(self):
        fast = passive('Fast', lines=[('B', 'melee_dmg', 900, 0, (0,))],
                       conditions=[('GetCharac', 'dodge', '>=', 30)])
        worn, runes, _offered = self.solved({'melee_dmg': 1}, {FAST: fast})
        self.assertEqual([FAST], worn.passives)
        self.assertIn(DODGE, runes)
        self.assertIn(MELEE, runes)

    def test_a_passive_for_a_stat_with_no_weight_brings_no_rune(self):
        locker = passive('Locker', conversions=[('tackle', 'ranged_dmg', 2, 0, 1, (), 4)])
        _worn, runes, offered = self.solved({'melee_dmg': 1}, {LOCKER: locker})
        self.assertEqual({MELEE}, runes)
        self.assertNotIn(TACKLE, offered)
