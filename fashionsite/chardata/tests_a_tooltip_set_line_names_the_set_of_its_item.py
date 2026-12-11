# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A screenshot tooltip names the item's set under its name: that line is not a request for the whole set."""

from unittest import mock

from django.test import SimpleTestCase

from chardata import text_build_import
from chardata.text_build_import import read_items
from fashionistapulp.structure import get_structure


def _set_with_pieces(version, count):
    structure = get_structure(version)
    for item_set in structure.get_sets_list():
        set_name = item_set.localized_names.get('fr') or ''
        pieces = [structure.get_item_by_id(i) for i in item_set.items]
        names = [structure.get_item_name_in_language(p, 'fr') or '' for p in pieces]
        if (len(pieces) >= count + 2 and set_name.startswith('Panoplie ')
                and all(len(n) > 8 and n != set_name for n in names)):
            return set_name, pieces[:count], names[:count], len(pieces)
    raise AssertionError('no set on %s' % version)


class ATooltipSetLineTests(SimpleTestCase):

    def test_the_set_line_under_each_item_adds_no_other_piece(self):
        set_name, pieces, names, _total = _set_with_pieces('dofus3', 2)
        paste = '\n'.join(
            line for name, piece in zip(names, pieces)
            for line in (name, 'Niveau %d' % piece.level, set_name, 'EFFETS', '30 Vitalité'))
        read = read_items(paste, 'dofus3', 'fr')
        self.assertEqual([p.id for p in pieces], read['item_ids'])
        self.assertFalse(read['truncated'])

    def test_a_set_named_on_its_own_line_still_brings_every_piece(self):
        set_name, _pieces, _names, total = _set_with_pieces('dofus3', 2)
        read = read_items(set_name, 'dofus3', 'fr')
        self.assertEqual(min(total, 16), len(read['item_ids']))

    def test_a_set_line_under_an_item_of_another_set_still_brings_that_set(self):
        set_name, _pieces, _names, total = _set_with_pieces('dofus3', 2)
        structure = get_structure('dofus3')
        other = next(i for i in structure.get_items_list()
                     if not getattr(i, 'removed', False) and i.set is None
                     and len(structure.get_item_name_in_language(i, 'fr') or '') > 8)
        paste = '\n'.join([structure.get_item_name_in_language(other, 'fr'), set_name])
        read = read_items(paste, 'dofus3', 'fr')
        self.assertEqual(other.id, read['item_ids'][0])
        self.assertEqual(1 + min(total, 15), len(read['item_ids']))


class ATooltipLevelLineTests(SimpleTestCase):

    def test_the_level_line_of_a_tooltip_spends_no_closest_name_search(self):
        lines = ['Niveau 102 + Amulette', '& Niveau 99 + R Bottes', 'Level 60 + Ring',
                 'Nivel 200 + Sombrero', 'Stufe 7 + Hut']
        with mock.patch.object(text_build_import, '_closest_pool_entry',
                               wraps=text_build_import._closest_pool_entry) as search:
            read = read_items('\n'.join(lines), 'dofus3', 'fr')
        self.assertEqual(0, search.call_count)
        self.assertEqual([], read['item_ids'])
