# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The creation page learns which elements a class can hit with at each range, the way the
search decides that it has no turn."""

import os

from django.test import TestCase

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_build_options, wakfu_spell_reach, wakfu_spells_data
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp import wakfu_criteria, wakfu_presets, wakfu_turn, wakfu_value
from fashionistapulp.structure import get_structure

URL = '/wakfu/setup/spells/'


class TheWakfuSetupPageKnowsWhichElementsARangeHasTests(TestCase):
    def setUp(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.classes = [ident for ident, _name in wakfu_spells_data.index('en').classes]

    def test_the_levels_say_what_a_turn_of_the_class_at_that_level_says(self):
        without = 0
        for class_id in self.classes[::4]:
            levels = wakfu_spell_reach.first_levels(class_id)
            ceiling = wakfu_value.resource_ceiling(
                wakfu_criteria.base_values(get_structure('wakfu'), class_id))
            for level in (6, 245):
                rows = wakfu_spells_data.figures(class_id, level).damage
                for reach in wakfu_spell_reach.RANGES:
                    for element in wakfu_value.ELEMENTS:
                        role = wakfu_value.Role((element,), reach)
                        hits = wakfu_turn.TurnModel(rows, role).damage(ceiling) > 0
                        without += not hits
                        self.assertEqual(hits, levels[reach].get(element, 999) <= level,
                                         (class_id, level, reach, element))
        self.assertGreater(without, 0)

    def test_the_page_carries_the_address_and_the_words_of_the_warning(self):
        with wakfu_flag(True):
            html = self.client.get('/wakfu/setup/').content.decode('utf-8')
        self.assertIn('id="wk-no-spell"', html.replace('id=wk-no-spell', 'id="wk-no-spell"'))
        self.assertIn(URL, html)
        self.assertIn('the search would find nothing', html)
        self.assertIn('is greyed out', html)
        self.assertIn('Roles that work:', html)

    def test_the_roles_greyed_out_are_the_ones_the_form_refuses(self):
        structure = get_structure('wakfu')
        refused = 0
        with wakfu_flag(True):
            for class_id in self.classes[::5]:
                for level in (6, 230):
                    greyed = self.client.get(
                        URL, {'class': class_id, 'level': level}).json()['refused_roles']
                    for role in wakfu_presets.ROLE_PRESETS:
                        found = wakfu_build_options.problems(
                            structure, level, wakfu_build_options.WakfuChoices(
                                class_id=class_id, preset=role, elements=('fire', 'air')))
                        self.assertEqual(role in greyed, bool(found), (class_id, level, role))
                        refused += bool(found)
        self.assertGreater(refused, 0)

    def test_the_refusal_of_a_role_names_the_ones_that_work(self):
        cra = 9
        with wakfu_flag(True):
            answer = self.client.post('/wakfu/createproject/', {
                'class': cra, 'level': 230, 'role': 'heal', 'element': ['air']})
        self.assertEqual(400, answer.status_code)
        self.assertEqual(['Damage', 'Tank', 'Positioning', 'Mule (Prospecting and Wisdom)'],
                         answer.context['refusal_list'][0].split('Roles that work: ')[1].split(', '))

    def test_the_answer_holds_both_ranges_and_refuses_an_unknown_class(self):
        with wakfu_flag(True):
            for class_id in self.classes[:3]:
                answer = self.client.get(URL, {'class': class_id})
                self.assertEqual({'levels', 'range'}, set(answer.json()))
                self.assertEqual(set(wakfu_spell_reach.RANGES), set(answer.json()['levels']))
            for asked in ({}, {'class': '999'}, {'class': 'x'}):
                self.assertEqual(404, self.client.get(URL, asked).status_code)
