# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page after the player edits the build in the enchantment workshop."""

import re

from django.urls import reverse

from chardata import (wakfu_build_options, wakfu_builds, wakfu_enchant, wakfu_page_turn,
                      wakfu_solution, wakfu_solution_page)
from chardata.solution import set_minimal_solution
from chardata.util import shared_build_path
from chardata.wakfu_enchant_for_tests import CRA, LEVEL, solved
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution
from fashionistapulp.structure import get_structure

EDITED = 'set by hand in the enchantment workshop'


class TheResultPageReadsTheWorkshopTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.structure = get_structure('wakfu')
        choices = wakfu_build_options.WakfuChoices(
            class_id=CRA, elements=('fire',), preset='damage_distance_single')
        self.char.level = LEVEL
        self.char.link_shared = True
        self.char.save()
        self.stored = wakfu_solution.from_result(
            self.structure, LEVEL, choices, 'key', solved())
        set_minimal_solution(self.char, self.stored)
        self.snap = wakfu_enchant.stored_result(self.char)
        self.own = wakfu_enchant.solver_choices(self.snap)

    def edited(self, **fields):
        wakfu_enchant.save(self.char, self.snap, self.own._replace(**fields))
        return wakfu_enchant.edited_solution(self.structure, self.char, self.stored)

    def test_a_build_nobody_edited_shows_the_solvers_result(self):
        self.assertIs(self.stored, wakfu_enchant.edited_solution(
            self.structure, self.char, self.stored))
        self.assertNotIn(EDITED, self.text())

    def test_choices_equal_to_the_solvers_give_the_solvers_figures(self):
        found = self.edited()
        self.assertTrue(found.enchanted)
        for name in ('totals', 'sheet_totals'):
            self.assertEqual(
                {key: value for key, value in getattr(self.stored, name).items() if value},
                {key: value for key, value in getattr(found, name).items() if value}, name)
        for name in ('runes', 'sublimations', 'specials', 'states', 'aptitudes', 'unspent',
                     'life', 'sheet_life', 'shortfalls', 'left_out', 'order_unsure'):
            self.assertEqual(getattr(self.stored, name), getattr(found, name), name)

    def test_aptitudes_taken_off_leave_both_pages_and_their_points_come_back(self):
        found = self.edited(aptitudes={})
        self.assertEqual({}, found.aptitudes)
        self.assertEqual(sum(self.stored.aptitudes.values()) + sum(self.stored.unspent.values()),
                         sum(found.unspent.values()))
        self.assertEqual(wakfu_enchant.read(
            self.structure, self.snap, self.own._replace(aptitudes={})).totals,
            {key: value for key, value in found.totals.items() if value})
        turn = wakfu_page_turn.whole(wakfu_page_turn.turn_of_set(found))
        self.assertNotEqual(wakfu_page_turn.whole(wakfu_page_turn.turn_of_set(self.stored)), turn)
        for path in (None, shared_build_path(self.char)):
            with self.subTest(path=path):
                text = self.text(path)
                self.assertIn(EDITED, text)
                self.assertIn('resistance: {:,}'.format(turn), text)

    def test_the_sockets_are_drawn_in_the_order_the_player_gave_them(self):
        position, held = next((position, held) for position, held in sorted(self.own.runes.items())
                              if len(held) == 4)
        order = (1, 3, 1, 2)
        self.edited(sublimations={}, specials={}, runes={
            position: tuple((colour, None, None) for colour in order)})
        for path in (None, shared_build_path(self.char)):
            with self.subTest(path=path):
                card = self.text(path).split('id="slot-%s"' % position)[1].split('</article>')[0]
                drawn = card.split('class="wakfu-sockets"')[1].split('wakfu-gear-name')[0]
                self.assertEqual(
                    [wakfu_solution_page.RUNE_COLOURS[colour][0] for colour in order],
                    re.findall(r'wakfu-rune wakfu-rune-(\w+)"', drawn))

    def test_the_comparison_and_the_gallery_card_show_the_figures_of_the_page(self):
        self.edited(runes={}, aptitudes={})
        page = self.client.get(self.path('solution')).context['stat_groups']
        shown = {row['name']: (row['sheet'], row['fight'])
                 for group in page for row in group['rows']}
        solver = wakfu_solution_page.build(self.structure, self.stored, 'en')['stat_groups']
        self.assertNotEqual(shown, {row['name']: (row['sheet'], row['fight'])
                                    for group in solver for row in group['rows']})
        other = make_char(self.owner)
        set_minimal_solution(other, make_solution(other))
        compared = self.client.get('/wakfu/compare_sets/%d/%d' % (self.char.pk, other.pk))
        self.assertEqual(shown, {
            row['name']: (row['cells'][0]['sheet'], row['cells'][0]['fight'])
            for group in compared.context['stat_groups'] for row in group['rows']
            if row['cells'][0]})
        card = {one['label']: int(one['value'].replace(',', ''))
                for one in wakfu_builds.gallery_facts(self.char)['compact_stats']}
        self.assertGreater(len(card), 2)
        self.assertEqual({name: shown[name][1] for name in card}, card)

    def test_the_stored_set_keeps_the_solvers_choices(self):
        self.edited(runes={})
        self.assertEqual(self.stored.runes, self.held().runes)

    def test_edits_made_for_other_pieces_are_not_shown(self):
        self.edited(aptitudes={})
        gone = next(iter(self.stored.item_per_slot))
        other = wakfu_solution.WakfuSolution(**dict(
            vars(self.stored),
            item_per_slot={slot: item for slot, item in self.stored.item_per_slot.items()
                           if slot != gone},
            spread=tuple(row for row in self.stored.spread if row[0] != gone)))
        set_minimal_solution(self.char, other)
        self.assertIs(other, wakfu_enchant.edited_solution(self.structure, self.char, other))

    def test_the_owner_can_open_the_workshop_from_the_page(self):
        address = reverse('wakfu:enchant', args=(self.char.id,))
        self.assertIn('href="%s"' % address, self.text())
        self.assertNotIn(address, self.text(shared_build_path(self.char)))
