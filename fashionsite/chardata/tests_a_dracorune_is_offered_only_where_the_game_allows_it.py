# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""dracorune_terms.offers says yes only for a key the item's own lines give, on a piece the game lets take a rune."""

from copy import deepcopy
from unittest import mock

from django.test import SimpleTestCase

from chardata.dracorune_fixtures import bare, element_key, element_move, piece, runes, structure
from chardata.dracorune_import import checked
from chardata.dracorune_locks import valid_locks
from fashionistapulp import dracorune_terms


class ADracoruneIsOfferedOnlyWhereTheGameAllowsItTests(SimpleTestCase):

    def setUp(self):
        self.source, self.target = element_move()
        self.key = element_key(self.source, self.target)

    def offers(self, item, key=None):
        return dracorune_terms.offers(item, key or self.key, structure(), runes())

    def test_a_piece_with_the_source_line_takes_the_move(self):
        self.assertTrue(self.offers(piece('Hat', {self.source: 40})))

    def test_a_piece_without_the_source_line_does_not(self):
        self.assertFalse(self.offers(piece('Hat', {'vit': 300})))

    def test_a_piece_the_game_marks_impossible_does_not(self):
        hat = piece('Hat', {self.source: 40})
        for flag in sorted(dracorune_terms.NO_DRACORUNE_FLAGS):
            with self.subTest(flag=flag):
                hat.flags = [flag]
                self.assertFalse(self.offers(hat))

    def test_a_type_outside_the_runes_file_does_not(self):
        found = structure()
        kinds = set(runes()['item_types'])
        other = next(item for item in found.get_available_items_list()
                     if found.get_type_name_by_id(item.type) not in kinds)
        self.assertFalse(self.offers(bare(deepcopy(other), {self.source: 40})))

    def test_an_unknown_or_unreadable_key_does_not(self):
        hat = piece('Hat', {self.source: 40})
        for key in ('element:no>such', '', None, 7, ('element', self.target)):
            with self.subTest(key=key):
                self.assertFalse(dracorune_terms.offers(hat, key, structure(), runes()))

    def test_no_item_or_no_runes_file_does_not(self):
        hat = piece('Hat', {self.source: 40})
        self.assertFalse(dracorune_terms.offers(None, self.key, structure(), runes()))
        self.assertFalse(dracorune_terms.offers(hat, self.key, structure(), None))

    def test_the_link_check_and_the_lock_check_say_the_same(self):
        hat = piece('Hat', {self.source: 40})
        bad = 'element:no>such'
        with self._serving(hat):
            valid, unread = checked({'dracorunes': [(hat.id, self.key), (hat.id, bad)]}, 'beta')
            self.assertEqual([(hat.id, self.key)], valid)
            self.assertEqual([hat.id], unread)
            self.assertEqual({'hat': self.key},
                             valid_locks({'hat': self.key, 'cloak': bad},
                                         {'hat': hat.id, 'cloak': hat.id}, 'beta'))

    def _serving(self, item):
        found = structure()
        real = found.get_item_by_id
        return mock.patch.object(found, 'get_item_by_id',
                                 side_effect=lambda item_id: item if item_id == item.id else real(item_id))
