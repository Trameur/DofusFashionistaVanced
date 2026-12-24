# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page names, in the page's language, the creatures and the battleground
bonuses its figures leave out."""

import contextlib
import html

from django.utils import translation

from chardata import wakfu_encyclopedia_data, wakfu_solution_page
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution
from fashionistapulp import wakfu_presets
from fashionistapulp.structure import get_structure

OSAMODAS, ENIRIPSA, SADIDA = 2, 7, 10
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
SUMMONS = 'Your summons are not counted at all'
CREATURES = 'Creatures counted only for what the texts of your spells give'
BATTLEGROUND = 'Set bonuses that only work on a battlefield'
# The three pieces that reach the first bonus of a set of level 80
SET, SET_LEVEL, PIECES = 620, 80, 3


class AWakfuResultPageNamesWhatItsFiguresLeaveOutTests(ResultPageCase):
    def store(self, **facts):
        solution = make_solution(self.char, **facts)
        set_minimal_solution(self.char, solution)
        return solution

    def left_out(self, language, **facts):
        with translation.override(language):
            return wakfu_solution_page.build(
                get_structure('wakfu'), make_solution(self.char, **facts), language)['left_out']

    def names(self, table, column, ident):
        with contextlib.closing(wakfu_encyclopedia_data.connect()) as conn:
            return dict(conn.execute('SELECT language, name FROM %s WHERE %s = ?'
                                     % (table, column), (ident,)))

    def worn_set(self):
        structure = get_structure('wakfu')
        fits = structure.get_type_positions()
        worn, names = {}, set()
        for ident in structure.aptitude_set_members[SET]:
            item = structure.items_dict[ident]
            place = next((position for kind, position in fits
                          if kind == item.type and position not in worn), None)
            if place and item.name not in names and len(worn) < PIECES:
                worn[place] = ident
                names.add(item.name)
        return worn

    def test_an_osamodas_page_names_its_summons_in_each_language(self):
        spells = [self.names('client_spell_texts', 'spell', ident)
                  for ident in wakfu_presets.SUMMON_SPELLS[OSAMODAS]]
        for language in LANGUAGES:
            with self.subTest(language=language):
                self.assertEqual([one[language] for one in spells],
                                 self.left_out(language, class_id=OSAMODAS)['summons'])

    def test_the_page_says_it_in_the_section_of_what_is_not_counted(self):
        self.store(class_id=OSAMODAS)
        text = html.unescape(self.text())
        section = text[text.index('What is not counted'):]
        self.assertIn(SUMMONS, section)
        self.assertIn('Gobgob', section)

    def test_a_sadida_page_names_its_dolls_once_each(self):
        found = self.left_out('fr', class_id=SADIDA)
        _spells, creatures = wakfu_presets.summons(SADIDA)
        self.assertEqual([], found['summons'])
        self.assertEqual([self.names('client_monster_names', 'monster', ident)['fr']
                          for ident in creatures], found['creatures'])

    def test_a_class_without_summons_gets_no_such_line(self):
        self.store(class_id=ENIRIPSA)
        text = self.text()
        for line in (SUMMONS, CREATURES, BATTLEGROUND):
            self.assertNotIn(line, text)

    def test_a_battleground_bonus_is_named_only_when_the_build_does_not_count_it(self):
        worn = self.worn_set()
        self.assertEqual(PIECES, len(worn))
        facts = {'item_per_slot': worn, 'level': SET_LEVEL}
        for language in LANGUAGES:
            with self.subTest(language=language):
                self.assertEqual(
                    [self.names('client_set_names', 'item_set', SET)[language]],
                    self.left_out(language, battleground=False, **facts)['battleground'])
        self.assertEqual([], self.left_out('en', battleground=True, **facts)['battleground'])
        fewer = dict(facts, item_per_slot=dict(list(worn.items())[:PIECES - 1]))
        self.assertEqual([], self.left_out('en', battleground=False, **fewer)['battleground'])
