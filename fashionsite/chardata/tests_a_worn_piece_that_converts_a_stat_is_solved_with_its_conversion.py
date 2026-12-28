import collections

from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import BOOTS, HELMET, item
from chardata.wakfu_invented_sublimation_model import (
    ALPHA, LEVEL, SublimationModelCase, state)

STRONG_HELM, WEAK_HELM, PLAIN_HELM, EARTH_BOOTS = 1801, 1802, 1803, 1804
EARTH, FIRE, WATER, AIR, ALL = ('res_%s_percent' % one for one in (
    'earth', 'fire', 'water', 'air', 'in'))
WEIGHTS = {EARTH: .5, FIRE: 1, WATER: 1, AIR: 1, ALL: 1}
# A share leaves the earth resistance three times and goes once to each other element
MOVES = [(origin, target, 0.0, 0.01, sign, ()) for origin in (EARTH, ALL)
         for target, sign in ((EARTH, -1),) * 3 + ((FIRE, 1), (WATER, 1), (AIR, 1))]
MOVED = -3 * .5 + 3
POINT = collections.Counter({EARTH: 305, ALL: 207})


class AWornPieceThatConvertsAStatTests(SublimationModelCase):
    @classmethod
    def catalogue(cls):
        return super().catalogue() + [
            item(STRONG_HELM, HELMET, 'Strong Helm', **{EARTH: 305, ALL: 207}),
            item(WEAK_HELM, HELMET, 'Weak Helm', **{EARTH: 305, ALL: 207}),
            item(PLAIN_HELM, HELMET, 'Plain Helm', **{EARTH: 340, ALL: 207}),
            item(EARTH_BOOTS, BOOTS, 'Earth Boots', **{EARTH: 100})]

    def solved(self, offered, gear, conditions=(), **options):
        """(objective, {position: piece worn}, notes), the objective read back on the set."""
        self.invent({1: state(conversions=MOVES, conditions=conditions)}, None, gear)
        others = [one['id'] for one in self.catalogue() if one['id'] not in offered]
        build, worn = self.sublimate(WEIGHTS, sublimations='none', forbidden=others, **options)
        self.assert_objective_is_read_back(build, worn)
        return (build.problem.objective_value,
                {position: piece.id for position, piece in worn.items()}, build.notes)

    def test_the_piece_is_worn_for_what_it_moves(self):
        for gear, best in (({STRONG_HELM: [(1, 10)]}, STRONG_HELM), ({}, PLAIN_HELM)):
            with self.subTest(best=best):
                self.assertEqual({'HEAD': best}, self.solved((STRONG_HELM, PLAIN_HELM), gear,
                                                             moves_at=POINT)[1])

    def test_a_step_that_holds_the_choices_of_a_set_still_counts_the_pieces(self):
        from fashionistapulp.wakfu_model import WakfuBuild
        others = [one['id'] for one in self.catalogue() if one['id'] not in (
            STRONG_HELM, PLAIN_HELM)]
        for gear, best in (({STRONG_HELM: [(1, 10)]}, STRONG_HELM), ({}, PLAIN_HELM)):
            for held in ({}, {FIRE: 30}):
                with self.subTest(best=best, held=held):
                    self.invent({1: state(conversions=MOVES)}, None, gear)
                    build = WakfuBuild(self.structure, LEVEL, WEIGHTS, others, class_id=ALPHA,
                                       fight_constants=held, moves_at=POINT)
                    self.assertEqual([best], [piece.id for piece in build.build().solve().values()])

    def test_each_share_is_worked_out_at_the_level_of_the_piece_and_at_the_point(self):
        gear = {STRONG_HELM: [(1, 10)], WEAK_HELM: [(1, 5)]}
        for helm, point, moved in ((STRONG_HELM, POINT, 30 + 20), (WEAK_HELM, POINT, 15 + 10),
                                   (STRONG_HELM, {EARTH: 40, ALL: -90}, 4),
                                   (STRONG_HELM, {}, 0)):
            with self.subTest(helm=helm, point=point):
                options = {'locked': ((helm, None),), 'moves_at': point}
                plain = self.solved((STRONG_HELM, WEAK_HELM), {}, **options)[0]
                worth, _worn, notes = self.solved((STRONG_HELM, WEAK_HELM), gear, **options)
                self.assertAlmostEqual(MOVED * moved, worth - plain, delta=1e-6)
                self.assertEqual([], notes)

    def test_the_totals_of_the_set_hold_what_it_moves_itself(self):
        self.invent({1: state(conversions=MOVES)}, None, {STRONG_HELM: [(1, 10)]})
        others = [one['id'] for one in self.catalogue() if one['id'] not in (
            STRONG_HELM, EARTH_BOOTS)]
        build, worn = self.sublimate(WEIGHTS, sublimations='none', forbidden=others,
                                     moves_at=POINT)
        self.assertEqual((405 - 3 * (40 + 20), 40 + 20),
                         tuple(build.totals(worn)[key] for key in (EARTH, FIRE)))

    def test_the_rounds_of_a_solve_wear_the_piece_that_spreads_the_resistances(self):
        from fashionistapulp import wakfu_value
        role = wakfu_value.Role(('fire',), 'distance', shares={'damage': .5, 'life': .5})
        others = [one['id'] for one in self.catalogue() if one['id'] not in (
            STRONG_HELM, PLAIN_HELM)]
        for sublimations in ('none', 'optimistic'):
            for gear, best in (({STRONG_HELM: [(1, 10)]}, STRONG_HELM), ({}, PLAIN_HELM)):
                with self.subTest(sublimations=sublimations, best=best):
                    self.invent({1: state(conversions=MOVES)}, None, gear)
                    result = wakfu_value._solve(
                        self.structure, LEVEL, role, others, 5, True, class_id=ALPHA,
                        sublimations=sublimations, passives='none')
                    self.assertEqual({best}, result.best.ids)

    def test_two_worn_pieces_each_count_for_what_they_move(self):
        offered = (STRONG_HELM, EARTH_BOOTS)
        plain = self.solved(offered, {}, moves_at=POINT)[0]
        worth = self.solved(offered, {STRONG_HELM: [(1, 10)], EARTH_BOOTS: [(1, 5)]},
                            moves_at=POINT)[0]
        self.assertAlmostEqual(MOVED * (50 + 25), worth - plain, delta=1e-6)

    def test_a_piece_that_is_not_worn_moves_nothing(self):
        offered = (PLAIN_HELM, STRONG_HELM)
        options = {'locked': ((PLAIN_HELM, None),), 'moves_at': POINT}
        self.assertAlmostEqual(self.solved(offered, {}, **options)[0],
                               self.solved(offered, {STRONG_HELM: [(1, 10)]}, **options)[0],
                               delta=1e-6)

    def test_a_state_that_cannot_be_read_is_left_out_and_said(self):
        condition = [('GetCharac', EARTH, '>=', 100)]
        plain = self.solved((STRONG_HELM,), {}, moves_at=POINT)[0]
        for options in ({}, {'moves_at': POINT, 'conditions': condition}):
            with self.subTest(**options):
                worth, _worn, notes = self.solved((STRONG_HELM,), {STRONG_HELM: [(1, 10)]},
                                                  **options)
                self.assertAlmostEqual(plain, worth, delta=1e-6)
                self.assertEqual(['gear state 1 has a condition, it is left out'], notes)
