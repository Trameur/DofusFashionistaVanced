from chardata.tests_wakfu_runes_enter_every_total_and_gate import socketed
from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import BELT, HELMET, item
from chardata.wakfu_invented_sublimation_model import SublimationModelCase, state

SPREAD_HELM, WATER_BELT = 1611, 1612
FOCUS, SCROLL = 11, 150
WEIGHTS = {'dmg_fire_percent': 1, 'dmg_water_percent': 0.5, 'ap': 100, 'hp': 0.001}


class AStateReadsASpreadLineWhereItLandsTests(SublimationModelCase):
    """A helmet with 600 mastery in one element, which the weights land on fire, and a belt
    with 100 water mastery."""

    @classmethod
    def catalogue(cls):
        helm = socketed(item(SPREAD_HELM, HELMET, 'Spread Helm', hp=1))
        helm['lines'].append({'stat': 'DMG_IN_PERCENT', 'value': 600, 'elements': 1})
        return super().catalogue() + [
            helm, socketed(item(WATER_BELT, BELT, 'Water Belt', dmg_water_percent=100))]

    def solve_with(self, **parts):
        self.invent({FOCUS: state(lines=[('A', 'ap', 1, 0, parts.pop('guards', ()))], **parts)},
                    {SCROLL: (FOCUS, 1, 'epic', ())})
        build, worn = self.sublimate(WEIGHTS)
        self.assertEqual((SPREAD_HELM, WATER_BELT), (worn['HEAD'].id, worn['BELT'].id))
        self.assertEqual(600, worn.sheet_totals['dmg_fire_percent'])
        return build, worn

    def test_a_share_of_the_generic_mastery_leaves_the_landed_line_alone(self):
        build, worn = self.solve_with(
            conversions=[('dmg_in_percent', 'dmg_in_percent', 0.3, 0, -1, ())])
        self.assertTrue(worn.specials)
        self.assertEqual(600, worn.totals['dmg_fire_percent'])
        self.assertEqual(0, worn.totals['dmg_in_percent'])
        self.assert_objective_is_read_back(build, worn)

    def test_a_share_of_the_element_takes_the_landed_line(self):
        build, worn = self.solve_with(
            conversions=[('dmg_fire_percent', 'dmg_fire_percent', 0.1, 0, -1, ())])
        self.assertTrue(worn.specials)
        self.assertEqual(540, worn.totals['dmg_fire_percent'])
        self.assert_objective_is_read_back(build, worn)

    def test_a_comparison_of_two_elements_counts_the_landed_line(self):
        text = 'GetCharac("DMG_FIRE_PERCENT") > GetCharac("DMG_WATER_PERCENT")'
        build, worn = self.solve_with(conditions=[('text', text, '', 0)], guards=(0,))
        self.assertTrue(worn.specials)
        self.assertEqual(worn.sheet_totals['ap'] + 1, worn.totals['ap'])
        self.assert_objective_is_read_back(build, worn)
