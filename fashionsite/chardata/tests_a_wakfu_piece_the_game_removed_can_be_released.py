# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A locked or forbidden piece that left the game is named on the page and can be let go."""

from chardata import wakfu_build_options
from chardata.wakfu_solution_for_tests import ResultPageCase
from fashionistapulp.structure import get_structure

LOST = 999999999


class AWakfuPieceTheGameRemovedCanBeReleasedTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.removed = min(one.id for one in get_structure('wakfu').get_items_list()
                           if one.removed)

    def test_a_lock_is_shown_then_released(self):
        for ident in (self.removed, LOST):
            with self.subTest(ident):
                wakfu_build_options.store(self.char, wakfu_build_options.lock(
                    self.choices(), ident, 'FIRST_WEAPON'))
                self.assertIn('value="%d"' % ident, self.text())
                self.client.post(self.path('setitemlocked'), {'item_id': ident})
                self.assertEqual((), self.choices().locked)

    def test_a_forbidden_piece_is_shown_then_allowed(self):
        for ident in (self.removed, LOST):
            with self.subTest(ident):
                wakfu_build_options.store(self.char, wakfu_build_options.forbid(
                    self.choices(), ident))
                self.assertIn('value="%d"' % ident, self.text())
                self.client.post(self.path('setitemforbidden'), {'item_id': ident})
                self.assertEqual((), self.choices().forbidden)

    def test_a_removed_piece_cannot_be_locked_nor_forbidden(self):
        for name, asked in (('setitemlocked', {'locked': 'true', 'slot': 'FIRST_WEAPON'}),
                            ('setitemforbidden', {'forbidden': 'true'})):
            with self.subTest(name):
                answer = self.client.post(self.path(name), {'item_id': self.removed, **asked})
                self.assertEqual(404, answer.status_code)
