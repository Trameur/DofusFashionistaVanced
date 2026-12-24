from chardata.tests_wakfu_runes_enter_every_total_and_gate import socketed
from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import HELMET, item
from chardata.wakfu_invented_sublimation_model import (
    ALPHA, LEVEL, SublimationModelCase, state)

MASTERY_HELM, ONE_AP_HELM = 1601, 1602
SURGE, SCROLL = 9, 140


class ASublimationThatMovesTheWeightsTests(SublimationModelCase):
    """Without the sublimation 250 mastery beats one AP: 6 x 3.5 against 7 x 1. With its 2000
    mastery one AP wins: 7 x 21 against 6 x 23.5."""

    @classmethod
    def catalogue(cls):
        return super().catalogue() + [
            socketed(item(MASTERY_HELM, HELMET, 'Mastery Helm', dmg_fire_percent=250)),
            socketed(item(ONE_AP_HELM, HELMET, 'One Ap Helm', ap=1))]

    def search(self):
        from fashionistapulp import wakfu_value
        self.invent({SURGE: state(lines=[('A', 'dmg_in_percent', 2000, 0, ())])},
                    {SCROLL: (SURGE, 1, 'normal', ())})
        others = [one['id'] for one in self.catalogue()
                  if one['id'] not in (MASTERY_HELM, ONE_AP_HELM)]
        role = wakfu_value.DamageDealer(('fire',), 'distance', defense=0)
        return wakfu_value.solve(self.structure, LEVEL, role, forbidden=others,
                                 class_id=ALPHA, runes='none', sublimations='optimistic',
                                 passives='none')

    def test_the_search_goes_on_from_the_totals_of_the_floor(self):
        result = self.search()
        self.assertEqual({MASTERY_HELM}, set(result.rounds[0].ids))
        self.assertEqual({ONE_AP_HELM}, set(result.best.ids))
        self.assertTrue(result.best.worn.sublimations)

    def test_the_search_is_settled_on_the_set_it_keeps(self):
        result = self.search()
        self.assertEqual('key', result.settled_by)
        self.assertEqual(result.rounds[-1].key, result.best.key)
