# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The result page and the spell page of a Wakfu build show the same turn damage, and a page
that shows another figure says where it comes from."""

import os
import re

from chardata import wakfu_build_options, wakfu_deck, wakfu_enchant, wakfu_solution
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_spells_data as spells
from chardata.models import Char
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import IOP, LEVEL, ResultPageCase, make_char
from fashionistapulp import wakfu_solve
from fashionistapulp.structure import get_structure

NO_DECK = 'No deck is saved, so this turn takes the passives of the set:'
SAVED = 'This turn uses the saved deck.'
OTHER = 'The page of the build shows '
DAMAGE_PASSIVE = 'Carnage'


def solved_set(**choices):
    return wakfu_solve.solve_build(get_structure('wakfu'), level=LEVEL, class_id=IOP,
                                   seconds=60, rounds=1, **choices)


class BothWakfuPagesGiveOneTurnNumberTests(ResultPageCase):
    solved = None

    def setUp(self):
        super().setUp()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        cls = type(self)
        if cls.solved is None:
            cls.solved = solved_set(elements=('fire',), reach='melee')
        self.wear(self.char, cls.solved)

    def wear(self, char, result, **facts):
        structure = get_structure('wakfu')
        made = wakfu_solution.from_result(
            structure, char.level, wakfu_build_options.read(char), 'key', result)
        vars(made).update(facts)
        set_minimal_solution(char, made)

    def number_of_the_build(self, path=None):
        found = re.search(r'Expected damage of this turn, before the target.{1,6}s resistance:'
                          r'\s*(?:<[^>]*>\s*)*([\d,]+)', self.text(path))
        self.assertIsNotNone(found)
        return found.group(1)

    def spells_page(self, query='', char=None):
        return self.text(self.path('spells', char) + query)

    def number_of_the_spells(self, html):
        found = re.search(r'wakfu-turn-value"?><b>([\d,]+)</b>', html)
        self.assertIsNotNone(found)
        return found.group(1)

    def test_the_two_pages_agree_on_a_set_that_wears_a_damage_passive(self):
        names = {spells.index('en').spells[one].name for one in self.held().passives}
        self.assertIn(DAMAGE_PASSIVE, names)
        html = self.spells_page()
        self.assertEqual(self.number_of_the_build(), self.number_of_the_spells(html))
        self.assertIn(NO_DECK, html)
        self.assertIn(DAMAGE_PASSIVE, html[html.index(NO_DECK):][:300])
        self.assertNotIn(OTHER, html)

    def test_the_two_pages_agree_on_an_area_set_and_on_one_that_uses_both_ranges(self):
        for preset in ('damage_melee_area', 'damage_mixed_single'):
            with self.subTest(preset=preset):
                char = make_char(self.owner, preset=preset)
                self.wear(char, self.solved, preset=preset)
                html = self.spells_page(char=char)
                self.assertEqual(self.number_of_the_build(self.path('solution', char)),
                                 self.number_of_the_spells(html))
                self.assertNotIn(OTHER, html)

    def test_a_set_enchanted_by_hand_shows_the_turn_of_its_own_totals(self):
        before = self.number_of_the_build()
        char = Char.objects.get(pk=self.char.pk)
        snap = wakfu_enchant.stored_result(char)
        wakfu_enchant.save(char, snap, wakfu_enchant.choices_of(char, snap)._replace(
            aptitudes={}, runes={}))
        after = self.number_of_the_build()
        self.assertNotEqual(before, after)
        self.assertEqual(after, self.number_of_the_spells(self.spells_page()))

    def test_a_saved_deck_is_used_and_the_other_figure_is_named(self):
        damage = [one.id for one in spells.figures(IOP, LEVEL).damage
                  if one.branch == 'fire' and one.ap <= 4]
        wakfu_deck.store(self.char, wakfu_deck.Deck(tuple(damage[:1]), ()))
        self.char.save()
        html, whole = self.spells_page(), self.number_of_the_build()
        self.assertNotEqual(whole, self.number_of_the_spells(html))
        self.assertIn(SAVED, html)
        self.assertIn(OTHER + whole, html)
        self.assertNotIn(NO_DECK, html)

    def test_a_changed_setting_is_not_compared_with_the_page_of_the_build(self):
        html = self.spells_page('?goal=damage&element=fire&reach=melee&side=rear')
        self.assertNotIn(OTHER, html)
        self.assertNotIn(SAVED, html)

    def test_a_build_without_a_set_takes_no_passive(self):
        html = self.spells_page(char=make_char(self.owner))
        self.assertNotIn(NO_DECK, html)
        self.assertNotIn(OTHER, html)
