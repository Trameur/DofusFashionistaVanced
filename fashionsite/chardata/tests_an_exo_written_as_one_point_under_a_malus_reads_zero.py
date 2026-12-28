# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A point of AP, MP or range written under a piece that removes some gives back one point: the build saves, shows and counts the same line."""

from chardata.lock_forbid import get_stat_overrides, set_stat_overrides
from chardata.models import Char
from chardata.solution import get_solution
from chardata.solution_result import AttributeLine, evolve_result_item
from chardata.tests_a_build_sent_in_the_roxx_norm_comes_back_the_same import _NormRoundTrip
from chardata.tests_a_cancelled_malus_comes_back_from_the_copied_text import (KEYS, VERSIONS,
                                                                              malus_piece)
from chardata.text_build_import import _jets_de_la_piece, read_items
from fashionistapulp.exo_options import exo_per_item
from fashionistapulp.structure import get_structure, set_current_game_version

WORDS = {'ap': 'PA', 'mp': 'PM', 'range': 'PO'}


def _worn_lines(char, item):
    """(the texts on the card, the build's totals) of the char wearing that piece."""
    solution = get_solution(char)
    worn = next(found for found in solution.item_list if found.item_added and found.id == item.id)
    evolve_result_item(worn)
    return [line.text for line in worn.stats_lines], solution.get_stats_total()


class AnExoWrittenAsOnePointUnderAMalusReadsZeroTests(_NormRoundTrip):

    def each(self):
        for version in VERSIONS:
            self.version = version
            self.structure = get_structure(version)
            for key in KEYS:
                item, stat = malus_piece(self.structure, key)
                yield version, item, stat, self.subTest(version=version, stat=key, item=item.name)

    def worn(self, version, item, rolls=None):
        off = 0 if exo_per_item(version) else False
        char, _items = self.make([item.ankama_id], 'Iop',
                                 {'ap_exo': off, 'mp_exo': off, 'range_exo': off})
        if rolls:
            set_stat_overrides(char, {item.id: rolls})
        set_current_game_version(version)
        return Char.objects.get(id=char.id)

    def test_the_pasted_text_gives_the_line_the_exo_makes(self):
        for version, item, stat, case in self.each():
            with case:
                name = self.structure.get_item_name_in_language(item, 'fr')
                for value in ('+1', '1', '+0'):
                    read = read_items('%s\n%s %s' % (name, value, WORDS[stat.key]), version, 'fr')
                    self.assertEqual({item.id: {stat.id: 0}}, read['overrides'], value)
                    self.assertEqual([], read['refused_rolls'])

    def test_the_imported_build_shows_on_the_card_what_it_counts(self):
        for version, item, stat, case in self.each():
            with case:
                name = self.structure.get_item_name_in_language(item, 'fr')
                before = _worn_lines(self.worn(version, item), item)[1][stat.key]
                read = read_items('%s\n+1 %s' % (name, WORDS[stat.key]), version, 'fr')
                card, totals = _worn_lines(self.worn(version, item, read['overrides'][item.id]), item)
                self.assertIn(AttributeLine(stat.key, 0, stat.name).text, card)
                self.assertEqual(before + 1, totals[stat.key])

    def test_a_build_saved_with_the_point_shows_what_it_counts(self):
        for version, item, stat, case in self.each():
            with case:
                before = _worn_lines(self.worn(version, item), item)[1][stat.key]
                char = self.worn(version, item, {stat.id: 1})
                card, totals = _worn_lines(char, item)
                self.assertIn(AttributeLine(stat.key, 0, stat.name).text, card)
                self.assertEqual(before + 1, totals[stat.key])
                self.assertEqual({item.id: {stat.id: 1}}, get_stat_overrides(char))

    def test_a_piece_that_removes_more_gets_one_point_back(self):
        structure = get_structure('dofus3')
        stat = structure.get_stat_by_key('range')
        item = next(item for item in structure.get_items_list()
                    if dict(item.stats).get(stat.id, 0) < -1)
        malus = dict(item.stats)[stat.id]
        applied, _detail = _jets_de_la_piece(
            structure, item, [{'key': 'range', 'value': 1}], 'dofus3')
        self.assertEqual({stat.id: malus + 1}, applied)

    def test_a_value_no_piece_reaches_is_still_refused(self):
        structure = get_structure('dofus3')
        item, stat = malus_piece(structure, 'ap')
        applied, detail = _jets_de_la_piece(structure, item, [{'key': 'ap', 'value': 30}], 'dofus3')
        self.assertEqual({}, applied)
        self.assertEqual([(30, True)], [(line['value'], line['too_large']) for line in detail])
