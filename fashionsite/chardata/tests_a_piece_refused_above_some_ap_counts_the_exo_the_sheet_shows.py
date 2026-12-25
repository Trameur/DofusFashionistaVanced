# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The solver counts the exo point the sheet always adds, so a piece the game refuses above some AP is not worn with it."""

from fashionistapulp.exo_options import EXO_GLOBAL, EXO_PLACEMENT_OPTION
from fashionistapulp.modelresult import model_result_from_minimal

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece, stat_id
from chardata.transcendence_fixtures import exo_input, exo_value

GLOBAL = {'ap_exo': True, EXO_PLACEMENT_OPTION: EXO_GLOBAL}


def hats():
    """A strong hat refused above 0 AP, and a weak one."""
    strong = piece('Hat', {'vit': 500})
    strong.max_stats_to_equip = [(stat_id('ap'), 0)]
    return strong, piece('Hat', {'vit': 10}, number=1)


class APieceRefusedAboveSomeApCountsTheExoTheSheetShowsTests(BetaModelTestCase):

    def worn(self, model, model_input):
        return {item_id for item_id in self.solve(model, model_input).item_per_slot.values() if item_id}

    def test_a_global_exo_keeps_the_piece_off(self):
        strong, weak = hats()
        self.assertEqual({weak.id}, self.worn(SmallModel([strong, weak]),
                                              exo_input({'vit': 1}, 0, **GLOBAL)))

    def test_without_the_exo_the_piece_is_worn(self):
        strong, weak = hats()
        self.assertEqual({strong.id}, self.worn(SmallModel([strong, weak]), build_input({'vit': 1})))

    def test_an_exo_on_a_worn_piece_keeps_the_other_off(self):
        strong, weak = hats()
        boots = piece('Boots', {'vit': 1000})
        model = SmallModel([strong, weak, boots], stat_overrides={boots.id: {stat_id('ap'): 1}})
        self.assertEqual({weak.id, boots.id}, self.worn(model, build_input({'vit': 1})))
        self.assertEqual(1, exo_value(model, 'ap'))

    def test_a_reused_model_forgets_the_exo_of_the_last_build(self):
        strong, weak = hats()
        model = SmallModel([strong, weak])
        self.worn(model, exo_input({'vit': 1}, 0, **GLOBAL))
        self.assertEqual({strong.id}, self.worn(model, build_input({'vit': 1})))

    def test_an_exo_worth_nothing_is_still_on_the_sheet_and_in_the_solve(self):
        model = SmallModel([piece('Hat', {'vit': 10})])
        result = model_result_from_minimal(self.solve(model, exo_input({'vit': 1}, 0, **GLOBAL)))
        self.assertEqual((1, 1), (result.get_stats_total()['ap'], exo_value(model, 'ap')))
