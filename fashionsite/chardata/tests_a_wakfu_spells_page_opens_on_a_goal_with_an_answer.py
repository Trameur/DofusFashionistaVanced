# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page after the player edits the build in the enchantment workshop."""
"""The turn a Wakfu spells page opens on, and what it says when it computes nothing."""

import itertools
import re
from unittest import mock

from chardata import (
    wakfu_build_options, wakfu_deck, wakfu_page_turn, wakfu_solution_page, wakfu_spells_view)
from chardata.solution import set_minimal_solution
from chardata.wakfu_builds import class_names
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution
from fashionistapulp.structure import get_structure

FECA, ENIRIPSA = 1, 7
NOT_YET = 'not computed yet for this class'


class TheTurnTheSpellsPageOpensOnTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.char.level = 245
        self.char.save()

    def opened(self, preset, query='', class_id=FECA, name='Feca'):
        self.char.char_class = name
        self.char.save()
        wakfu_build_options.store(self.char, wakfu_build_options.WakfuChoices(
            class_id=class_id, preset=preset, elements=('earth',)))
        set_minimal_solution(self.char, make_solution(
            self.char, class_id=class_id, preset=preset, elements=('earth',)))
        response = self.client.get(self.path('spells') + query)
        self.assertEqual(200, response.status_code)
        return response

    def test_a_tank_or_a_healer_opens_on_a_goal_with_an_answer(self):
        for preset, class_id, name in (('tank', FECA, 'Feca'), ('heal', ENIRIPSA, 'Eniripsa')):
            with self.subTest(preset=preset):
                turn = self.opened(preset, class_id=class_id, name=name).context['turn']
                self.assertTrue(turn['casts'])
                self.assertFalse(turn['not_computed'])

    def test_the_result_page_shows_the_turn_the_spells_page_opens_on(self):
        for preset, class_id, name in (('tank', FECA, 'Feca'), ('support', FECA, 'Feca'),
                                       ('heal', ENIRIPSA, 'Eniripsa')):
            with self.subTest(preset=preset):
                turn = self.opened(preset, class_id=class_id, name=name).context['turn']
                response = self.client.get(self.path('solution'))
                shown = response.context
                self.assertEqual({'name': turn['goal_name'], 'value': turn['value']},
                                 shown['turn_goal'])
                self.assertIn(turn['goal'], ('heal', 'self_armor', 'ally_armor'))
                self.assertEqual([(one['name'], one['times']) for one in turn['casts']],
                                 [(one['name'], one['count']) for one in shown['turn']])
                header = response.content.decode('utf-8').partition('</header>')[0]
                goal = r'fm-sol-num-big">\s*<dt[^>]*>%s</dt>' % turn['goal_name']
                (self.assertNotRegex if preset == 'tank' else self.assertRegex)(header, goal)

    def test_a_tank_reads_its_hp_then_its_resistances_first(self):
        self.opened('tank', class_id=FECA, name='Feca')
        response = self.client.get(self.path('solution'))
        header = response.content.decode('utf-8').partition('</header>')[0]
        tiles = [' '.join(re.sub('<[^>]*>', ' ', one).split())
                 for one in re.findall(r'<dt class="fm-sol-num-k">(.*?)</dt>', header, re.S)]
        self.assertEqual(['HP', 'Resistances', 'AP'], tiles[:3])
        self.assertEqual(1, header.count('fm-sol-num-big'))
        self.assertEqual('hp', response.context['headline'][0]['key'])
        self.assertIn(response.context['resistance_range'], header)

    def test_the_resistance_range_goes_from_the_least_to_the_greatest(self):
        page = wakfu_solution_page._Page.__new__(wakfu_solution_page._Page)
        for percents, text in (((83, 89, 88, 83), '83-89%'), ((50, 50, 50, 50), '50%'),
                               ((-12, 4, 0, 3), '-12 / 4%')):
            rows = [{'fight_percent': one} for one in percents]
            with mock.patch.object(wakfu_solution_page._Page, 'resistances', return_value=rows):
                self.assertEqual(text, page.resistance_range())

    def test_a_deck_that_changes_the_turn_of_a_healer_names_the_figure_of_the_build(self):
        opened = self.opened('heal', class_id=ENIRIPSA, name='Eniripsa')
        build = self.client.get(self.path('solution')).context['turn_goal']['value']
        self.assertEqual((build, None),
                         (opened.context['turn']['value'], opened.context['set_turn']))
        second = opened.context['turn']['casts'][1]
        self.char.refresh_from_db()
        wakfu_deck.store(self.char, wakfu_deck.Deck((second['id'],), ()))
        page = self.client.get(self.path('spells'))
        self.assertNotEqual(build, page.context['turn']['value'])
        self.assertEqual(build, page.context['set_turn'])

    def test_a_support_of_any_class_opens_on_what_it_gives_most_to_its_allies(self):
        playable = [(class_id, name) for class_id, name in sorted(class_names('en').items())
                    if not list(wakfu_build_options.problems(
                        get_structure('wakfu'), self.char.level, wakfu_build_options.WakfuChoices(
                            class_id=class_id, preset='support', elements=('earth',))))]
        self.assertGreater(len(playable), 5)
        for class_id, name in playable:
            opened = self.opened('support', class_id=class_id, name=name).context['turn']
            given = {}
            for goal, reach in itertools.product(('ally_armor', 'heal', 'self_armor'),
                                                 wakfu_page_turn.REACHES):
                turn = self.client.get(self.path('spells') + '?goal=%s&reach=%s' % (
                    goal, reach)).context['turn']
                if turn and turn['casts']:
                    given[goal] = max(given.get(goal, 0), turn['value'])
            with self.subTest(name=name, given=given):
                own = given.pop('self_armor', 0)
                if any(given.values()):
                    self.assertEqual(max(given.values()), opened['value'])
                    self.assertEqual(opened['value'], given[opened['goal']])
                elif own:
                    self.assertEqual(('self_armor', own), (opened['goal'], opened['value']))
                else:
                    self.assertEqual('damage', opened['goal'])

    def test_a_role_without_a_figure_of_its_own_shows_none(self):
        self.opened('hindrance')
        self.assertIsNone(self.client.get(self.path('solution')).context['turn_goal'])

    def test_a_goal_nothing_is_computed_for_says_so_without_a_zero(self):
        response = self.opened('tank', '?reach=melee&goal=' + wakfu_spells_view.SELF_ARMOR)
        self.assertTrue(response.context['turn']['not_computed'])
        page = response.content.decode('utf-8')
        self.assertIn(NOT_YET, page)
        self.assertNotIn('No spell fits these settings.', page)
