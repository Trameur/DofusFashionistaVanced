# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""What the Wakfu guides say in words agrees with the data and the functions of the solver."""
from unittest import mock

from django.test import SimpleTestCase

from chardata import wakfu_guide_tables as tables
from chardata import wakfu_guides_content
from chardata import wakfu_solution_page
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp import (wakfu_aptitudes, wakfu_presets, wakfu_runes, wakfu_sublimations,
                             wakfu_value)

DISTANCE, ELEMENTAL = 27098, 27094
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class TheWakfuGuideProseAgreesWithTheDataTests(SimpleTestCase):
    def setUp(self):
        self.runes = tables._structure().shards

    def _value(self, ident, position):
        rune = self.runes[ident]
        tier = wakfu_runes.allowed_tier(rune, tables.EXAMPLE['item_level'])
        return wakfu_runes.value(rune, tier, position in rune.doubles)

    def test_two_socket_effects_have_no_stat(self):
        self.assertEqual(2, sum(1 for rune in self.runes.values() if rune.stat is None))

    def test_an_effect_is_doubled_on_one_or_two_kinds_of_item(self):
        for rune in self.runes.values():
            names = {tables._position_name(one, 'en') for one in rune.doubles
                     if one in tables.POSITION_TYPES or one == 'FIRST_WEAPON'}
            self.assertIn(len(names), (1, 2), rune.id)

    def test_the_right_socket_gives_a_third_more_on_the_cloak_and_double_on_the_belt(self):
        self.assertAlmostEqual(4 / 3, self._value(ELEMENTAL, 'BACK') / self._value(DISTANCE, 'BACK'))
        self.assertEqual(2, self._value(DISTANCE, 'BELT') / self._value(DISTANCE, 'BACK'))

    def test_the_last_two_steps_hold_most_of_the_shards(self):
        rune = self.runes[DISTANCE]
        top = len(rune.costs)
        whole = wakfu_runes.shards_at(rune, top)
        self.assertLess(wakfu_runes.shards_at(rune, top - 1), whole / 2)

    def test_critical_mastery_reaches_mastery_only_when_every_hit_is_critical(self):
        for chance, _hit, mastery, critical, _step in tables.critical_rows():
            if chance < 100:
                self.assertLess(critical, mastery, chance)
            else:
                self.assertAlmostEqual(critical, mastery)

    def test_life_leads_with_no_percent_hp_and_resistance_once_there_is_plenty(self):
        rows = tables.intelligence_rows()
        self.assertGreater(rows[0][1], rows[0][2])
        self.assertLess(rows[-1][1], rows[-1][2])

    def test_critical_hit_leads_critical_mastery_in_the_fortune_example(self):
        gains = [gain for _ident, gain in tables.fortune_rows()]
        self.assertGreater(gains[0], gains[1])

    def test_one_ap_is_worth_less_the_more_there_are(self):
        gains = [row[1] for row in tables.major_rows()]
        self.assertEqual(sorted(gains, reverse=True), gains)

    def test_a_damage_role_gives_lock_and_dodge_no_starting_weight(self):
        shares = dict(tables.role_shares())
        self.assertFalse({'lock', 'dodge'} & set(shares['damage']))
        self.assertIn('lock', shares['tank'])
        self.assertIn('dodge', shares['placement'])
        with wakfu_flag(True):
            for language in LANGUAGES:
                body = wakfu_guides_content.get_guide('wakfu-aptitudes', language)['body']
                self.assertIn(tables.number(wakfu_presets.PVP_SHARES['dodge'], language, 2),
                              body, language)

    def test_damage_counts_in_every_role_but_the_mule(self):
        for role, shares in tables.role_shares():
            self.assertEqual(role != 'mule', 'damage' in shares, role)

    def test_only_the_named_roles_start_with_weight_on_lock_or_dodge(self):
        shares = dict(tables.role_shares())
        self.assertEqual({'tank', 'hindrance'}, {role for role in shares if 'lock' in shares[role]})
        self.assertEqual({'placement'}, {role for role in shares if 'dodge' in shares[role]})

    def test_the_one_relic_rule_names_its_exception_while_the_data_has_one(self):
        structure = tables._structure()
        free = [item for item in structure.get_items_list()
                if wakfu_solution_page.unlimited_kind(structure, item)]
        words = {'en': 'leaves out of that limit', 'fr': 'ne comptent pas dans cette limite',
                 'es': 'no cuentan en ese límite', 'pt': 'não contam nesse limite',
                 'de': 'nicht zu dieser Grenze zählen'}
        with wakfu_flag(True):
            for language in LANGUAGES:
                body = wakfu_guides_content.get_guide('wakfu-optimizer', language)['body']
                self.assertEqual(bool(free), words[language] in body, language)

    def test_every_level_from_two_gives_a_characteristic_point(self):
        totals = [sum(wakfu_aptitudes.budgets(tables._structure(), level).values())
                  for level in range(1, tables.top_level() + 1)]
        self.assertEqual(0, totals[0])
        self.assertTrue(all(after > before for before, after in zip(totals, totals[1:])))

    def test_no_always_working_sublimation_changes_the_hit_that_triggers_it(self):
        theory_of_matter = 6000
        self.assertIn(theory_of_matter, tables.trigger_share_states())
        self.assertNotIn(theory_of_matter, tables.fixed_sublimations())
        self.assertTrue(tables.fixed_sublimations())

    def test_no_always_working_sublimation_gives_the_figure_of_the_first_turn_alone(self):
        states = wakfu_sublimations.load().STATES
        influence, slow_influence = 6026, 6039
        self.assertTrue(states[slow_influence]['first_turn'])
        self.assertIn(influence, tables.fixed_sublimations())
        self.assertEqual([], [states[one]['name'] for one in tables.fixed_sublimations()
                              if states[one]['first_turn']])

    def test_the_critical_table_keeps_the_decimal_of_a_steady_gain(self):
        gains = {round(row[4], 6) for row in tables.critical_rows() if row[0] < 100}
        self.assertEqual(1, len(gains))
        self.assertNotEqual(0, gains.pop() % 1)

    def test_the_example_hit_is_the_solvers_own(self):
        chance = wakfu_value.critical_chance(tables.EXAMPLE['ferocity'])
        self.assertAlmostEqual(0.23, chance)

    def test_with_no_sublimation_data_the_guide_drops_the_passages_that_need_it(self):
        with wakfu_flag(True), mock.patch.object(wakfu_sublimations, 'load', return_value=None):
            tables._resolved.cache_clear()
            try:
                for language in LANGUAGES:
                    for key in wakfu_guides_content.ORDER:
                        body = wakfu_guides_content.get_guide(key, language)['body']
                        self.assertNotIn('[[', body, (key, language))
            finally:
                tables._resolved.cache_clear()
