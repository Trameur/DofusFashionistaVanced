# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A roll recorded on a stat the catalogue lists on two rows of an item replaces both, in the solver as on the set page."""

from collections import Counter

from chardata.lock_forbid import set_inclusions_dict_and_check_exclusions
from chardata.solver_guard import pulp_solver_required
from chardata.tests_a_stat_maximum_bounds_or_stops_scoring_the_solved_set import _ASolve
from fashionistapulp.dofus_constants import TYPE_NAME_TO_SLOT
from fashionistapulp.model import Model
from fashionistapulp.modelresult import model_result_from_minimal
from fashionistapulp.structure import get_structure


def repeated_rows(structure):
    """[(item, stat id, total)] of every item listing a stat on two rows."""
    found = []
    for item in structure.get_available_items_list():
        rows, totals = Counter(), Counter()
        for stat_id, value in item.stats:
            rows[stat_id] += 1
            totals[stat_id] += value
        found += [(item, stat_id, totals[stat_id]) for stat_id, count in rows.items() if count > 1]
    return found


class _ARollCountsOnce(object):

    def solved_with_the_roll(self, item, stat_id, roll):
        """(what the solver counts, what the sheet shows) of the stat, with the item locked."""
        slot = TYPE_NAME_TO_SLOT[self.structure.get_type_name_by_id(item.type)]
        set_inclusions_dict_and_check_exclusions(self.char, {slot: item.id})
        model_input = self.model_input()
        overrides = {item.id: {stat_id: roll}}
        model_input.stat_overrides = overrides
        model = Model(stat_overrides=overrides)
        model.setup(model_input)
        model.run(1)
        self.assertEqual('Optimal', model.get_solved_status())
        result = model_result_from_minimal(model.get_result_minimal(), overrides)
        stat = self.structure.get_stat_by_id(stat_id)
        return (model.problem.pulp_vars['stat_%d' % stat_id].varValue,
                result.get_stats_total()[stat.key])

    def test_the_solver_counts_the_roll_the_sheet_shows(self):
        rows = repeated_rows(self.structure)
        self.assertTrue(rows)
        for item, stat_id, total in rows:
            with self.subTest(item=item.name):
                counted, shown = self.solved_with_the_roll(item, stat_id, total - 1)
                self.assertAlmostEqual(shown, counted, places=4)


@pulp_solver_required
class TouchARollCountsOnceTests(_ARollCountsOnce, _ASolve):
    version = 'touch'


@pulp_solver_required
class RetroARollCountsOnceTests(_ARollCountsOnce, _ASolve):
    version = 'retro'
    char_class = 'Ecaflip'


@pulp_solver_required
class ARollAtTheCatalogueIsNoOverTests(_ASolve):
    version = 'touch'

    def test_a_roll_at_the_sum_of_both_rows_is_not_above_the_catalogue(self):
        for item, stat_id, total in repeated_rows(get_structure('touch')):
            self.assertNotIn(item.id, Model(stat_overrides={item.id: {stat_id: total}})._overed_items)
            self.assertIn(item.id, Model(stat_overrides={item.id: {stat_id: total + 1}})._overed_items)
