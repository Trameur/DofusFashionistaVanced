# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A sublimation counts when three sockets in a row hold its colours in its order."""

from django.test import SimpleTestCase

from chardata import wakfu_enchant
from chardata.wakfu_enchant_for_tests import (four_socket_position, snapshot,
                                              three_colour_sublimation)
from fashionistapulp import wakfu_legality, wakfu_runes
from fashionistapulp.structure import get_structure

WHITE = wakfu_runes.WHITE


class ASublimationPatternNeedsItsColoursInOrderTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.structure = get_structure('wakfu')
        cls.snap = snapshot()
        cls.position = four_socket_position(cls.snap)
        cls.ident, cls.pattern = three_colour_sublimation()

    def rules(self, sockets, sublimation=None):
        """The rules broken by one item holding these sockets, everything else bare."""
        choices = wakfu_enchant.Choices(
            {self.position: tuple(sockets)},
            {self.position: sublimation} if sublimation else {}, {}, {})
        reading = wakfu_enchant.read(self.structure, self.snap, choices)
        return [problem.rule for problem in reading.problems
                if problem.position == self.position]

    def empty(self, *colours):
        return [(colour, None, None) for colour in colours]

    def test_the_colours_in_order_are_accepted_at_either_end_of_the_row(self):
        red_first = self.pattern[0]
        for colours in (self.pattern + (red_first,), (red_first,) + self.pattern):
            with self.subTest(colours=colours):
                self.assertEqual([], self.rules(self.empty(*colours), self.ident))

    def test_the_same_colours_in_another_order_are_refused(self):
        first, second, third = self.pattern
        self.assertEqual([wakfu_legality.SUBLIMATION_PATTERN],
                         self.rules(self.empty(second, first, third, third), self.ident))

    def test_a_white_socket_stands_for_any_colour_of_the_pattern(self):
        first, second, third = self.pattern
        for colours in ((WHITE, second, third, third), (first, WHITE, third, third),
                        (first, second, WHITE, first), (WHITE, WHITE, WHITE, first)):
            with self.subTest(colours=colours):
                self.assertEqual([], self.rules(self.empty(*colours), self.ident))

    def test_a_socket_with_no_colour_fits_no_pattern(self):
        first, _second, third = self.pattern
        self.assertEqual([wakfu_legality.SUBLIMATION_PATTERN],
                         self.rules(self.empty(first, None, third, first), self.ident))

    def test_a_rune_goes_in_its_colour_or_in_white_only(self):
        rune = min(wakfu_runes.valued(self.structure).values(), key=lambda one: one.id)
        other = next(colour for colour in (1, 2, 3) if colour != rune.colour)
        self.assertEqual([], self.rules([(rune.colour, rune.id, 1)]))
        self.assertEqual([], self.rules([(WHITE, rune.id, 1)]))
        self.assertEqual([wakfu_legality.RUNE_COLOUR], self.rules([(other, rune.id, 1)]))

    def test_a_rune_level_above_the_item_is_refused(self):
        rune = min(wakfu_runes.valued(self.structure).values(), key=lambda one: one.id)
        self.assertEqual([wakfu_legality.RUNE_TIER],
                         self.rules([(rune.colour, rune.id, len(rune.costs))]))

    def test_the_patterns_that_fit_are_the_ones_the_rules_accept(self):
        sockets = self.empty(*self.pattern)
        fitting = wakfu_enchant.fitting_patterns(sockets)
        self.assertIn(self.pattern, fitting)
        self.assertNotIn(tuple(reversed(self.pattern)), fitting)
