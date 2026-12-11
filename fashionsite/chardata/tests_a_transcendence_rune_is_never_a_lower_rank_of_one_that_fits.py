# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A stored transcendence rune is the highest rank of its stat that fits its piece, when the stat scores and no row forbids it."""

from unittest import mock

from fashionistapulp.model import MAXIMUM_ABSOLUTE

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, piece, stat_id
from chardata.transcendence_fixtures import beta_rune, trans_input

LOCK_MINIMUM = {'Lock': 1, 'Vitality': 320}


class ATranscendenceRuneIsNeverALowerRankOfOneThatFitsTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.pata, self.rata = beta_rune('lock', 2), beta_rune('lock', 3)
        self.plain = piece('Cloak', {'vit': 320}, 0)
        self.locked = piece('Cloak', {'vit': 200, 'lock': 7}, 1)

    def solved(self, weights, minimums, maximums=None):
        model = SmallModel([self.plain, self.locked])
        model_input = trans_input(weights, 1, minimums=minimums)
        model_input.maximum_stats = dict(maximums or {})
        model.setup(model_input)
        model.run()
        self.assertEqual('Optimal', model.get_solved_status())
        return model

    def column(self, model, rune):
        number, = {number for number, members in model.transcendence_classes.items()
                   if self.plain.id in members or self.locked.id in members}
        name, = [name for name, pair in model.transcendence_columns.items()
                 if pair == (number, rune['id'])]
        return model.problem.pulp_vars[name]

    def lower_rank_kept(self, model):
        """Moves the set the solver found from Rata to Pata, as a search stopped early may leave it."""
        rata, pata = self.column(model, self.rata), self.column(model, self.pata)
        self.assertEqual(1, round(rata.varValue))
        rata.varValue, pata.varValue = 0, 1
        lock = model.problem.pulp_vars['stat_%d' % stat_id('lock')]
        lock.varValue += self.pata['bonus'] - self.rata['bonus']
        self.assertTrue(model._solution_holds(()))
        self.assertEqual([self.pata['id']], [rune for _number, rune in model.chosen_transcendences()])

    def test_the_lower_rank_a_stopped_search_kept_is_raised_where_the_higher_one_fits(self):
        # Without the slot rows that already keep the lower rank off that cloak
        with mock.patch.object(SmallModel, '_transcendence_raisable', return_value=frozenset()):
            model = self.solved({'lock': 60}, LOCK_MINIMUM)
        self.assertEqual({'cloak': (self.plain.id, self.rata['id'])},
                         model.get_result_minimal().transcendences)
        self.lower_rank_kept(model)
        self.assertEqual({'cloak': (self.plain.id, self.rata['id'])},
                         model.get_result_minimal().transcendences)
        self.assertEqual(1, round(self.column(model, self.pata).varValue))

    def test_a_piece_only_the_lower_rank_fits_keeps_it(self):
        self.locked = piece('Cloak', {'vit': 320, 'lock': 7}, 1)
        self.plain = piece('Cloak', {'vit': 300}, 0)
        model = self.solved({'lock': 60}, LOCK_MINIMUM)
        self.assertIsNotNone(self.column(model, self.rata))
        self.assertEqual({'cloak': (self.locked.id, self.pata['id'])},
                         model.get_result_minimal().transcendences)

    def test_a_stat_weighing_zero_keeps_its_lower_rank(self):
        model = self.solved({'lock': 0, 'vit': 1}, {'Lock': 6, 'Vitality': 320})
        if round(self.column(model, self.rata).varValue):
            self.lower_rank_kept(model)
        self.assertEqual({'cloak': (self.plain.id, self.pata['id'])},
                         model.get_result_minimal().transcendences)

    def test_a_stat_weighing_below_zero_keeps_its_lower_rank(self):
        model = self.solved({'lock': -1, 'vit': 1}, {'Lock': 6, 'Vitality': 320})
        self.assertEqual({'cloak': (self.plain.id, self.pata['id'])},
                         model.get_result_minimal().transcendences)

    def test_a_maximum_the_higher_rank_breaks_keeps_the_lower_rank(self):
        model = self.solved({'lock': 60}, LOCK_MINIMUM,
                            maximums={'Lock': (7, MAXIMUM_ABSOLUTE)})
        self.assertEqual({'cloak': (self.plain.id, self.pata['id'])},
                         model.get_result_minimal().transcendences)
