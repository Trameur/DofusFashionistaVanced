# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import itertools

from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import AMULET, HELMET, item
from chardata.wakfu_invented_sublimation_model import (
    ALPHA, LEVEL, SublimationModelCase, state)
from fashionistapulp import wakfu_closest, wakfu_criteria, wakfu_defense

PERCENT_HELM, PLAIN_HELM, PERCENT_AMULET, PLAIN_AMULET, AP_AMULET = range(9601, 9606)
HP = {PERCENT_HELM: 300, PLAIN_HELM: 460, PERCENT_AMULET: 100, PLAIN_AMULET: 700, AP_AMULET: 1}
HELMS, AMULETS = (PERCENT_HELM, PLAIN_HELM), (PERCENT_AMULET, PLAIN_AMULET, AP_AMULET)


class TheClosestWakfuSetMissesTheLeastLifeTests(SublimationModelCase):
    @classmethod
    def catalogue(cls):
        return super().catalogue() + [
            item(ident, HELMET if ident in HELMS else AMULET, 'Life %d' % ident, hp=hp,
                 **({'ap': 1} if ident == AP_AMULET else {}))
            for ident, hp in HP.items()]

    def closest(self, pieces, percents, minimums):
        """The life and the other totals reached, in the figures the player reads."""
        self.invent({at: state(lines=[('A', wakfu_defense.LIFE_PERCENT, percent, 0, ())], cap=1)
                     for at, percent in enumerate(percents.values(), 1)},
                    gear={ident: ((at, 1),) for at, ident in enumerate(percents, 1)})
        base = wakfu_criteria.base_values(self.structure, ALPHA).get('hp', (0, 0))[0]
        shift = wakfu_defense.raw_life(LEVEL, {}) - base
        others = [one.id for one in self.structure.get_items_list() if one.id not in pieces]
        reached, reason = wakfu_closest.nearest_minimums(
            self.structure, level=LEVEL, class_id=ALPHA, preset='mule', elements=(),
            minimums=dict(minimums, hp=minimums['hp'] - shift), seconds=30, forbidden=others,
            aptitudes=None, runes=None, passives=None)
        self.assertIsNone(reason)
        return dict(reached, hp=reached['hp'] + shift)

    def life(self, worn, percents):
        return wakfu_defense.life(LEVEL, {
            'hp': sum(HP[one] for one in worn),
            wakfu_defense.LIFE_PERCENT: sum(percents.get(one, 0) for one in worn)})

    def test_a_percent_that_gives_less_life_in_all_is_not_chosen(self):
        for percent in range(0, 60, 4):
            percents = {PERCENT_HELM: percent}
            lives = [self.life((one,), percents) for one in HELMS]
            for asked in (max(lives) + 1, 2 * max(lives), 5 * max(lives)):
                with self.subTest(percent=percent, asked=asked):
                    self.assertEqual(max(lives), self.closest(HELMS, percents,
                                                              {'hp': asked})['hp'])

    def test_percents_that_add_up_are_weighed_together(self):
        for percents in ({PERCENT_HELM: 6, PERCENT_AMULET: 25},
                         {PERCENT_HELM: 5, PERCENT_AMULET: 40},
                         {PERCENT_HELM: 12, PERCENT_AMULET: 70},
                         {PERCENT_HELM: -20, PERCENT_AMULET: 60}):
            most = max(self.life(worn, percents) for worn in itertools.product(HELMS, AMULETS))
            with self.subTest(percents=percents):
                self.assertEqual(most, self.closest(HELMS + AMULETS, percents,
                                                    {'hp': 3 * most})['hp'])

    def test_a_life_a_set_has_is_not_missed(self):
        percents = {PERCENT_HELM: 6, PERCENT_AMULET: 60}
        worn = PERCENT_HELM, PERCENT_AMULET
        asked = self.life(worn, percents)
        self.assertEqual({'hp': asked, 'ap': 6}, self.closest(
            worn, percents, {'hp': asked, 'ap': 7}))
