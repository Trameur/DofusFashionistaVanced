# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A stat the reader edits on the spells page gives each state of the set exactly what the
solver counts on the edited stats, whatever passives the saved deck holds."""

import collections
import os
import re

from chardata import wakfu_deck, wakfu_spells_data, wakfu_spells_view
from chardata import wakfu_encyclopedia_data as data
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution
from fashionistapulp import wakfu_criteria, wakfu_sublimations
from fashionistapulp.structure import get_structure

LEVEL, XELOR = 245, 5
MEMORY, MOTIVATION = 756, 5237
FEATHERWEIGHT, FEATHERWEIGHT_STATE = 29513, 7088
SHEET = {'ap': 10, 'mp': 5, 'wp': 6, 'range': 2, 'ferocity': 30, 'dmg_in_percent': 500,
         'dmg_fire_percent': 300, 'dmg_water_percent': 300, 'dmg_earth_percent': 300,
         'dmg_air_percent': 300, 'block': 20, 'tackle': 100, 'dodge': 100}
EDITS = {'ap': (8, 11, 14), 'mp': (2, 6, 8), 'wp': (0, 8), 'ferocity': (0, 50, 80)}
OTHER_EDITS = (-50, 1, 800)


def stats_read(state):
    """The stats the conditions and the conversions of a state read."""
    found = {conversion[0] for conversion in state['conversions']}
    for condition in state['conditions']:
        parts = ([one for together in condition[3] for one in together]
                 if condition[0] == wakfu_sublimations.ANY else [condition])
        for part in parts:
            if wakfu_sublimations.condition_kind(part) == wakfu_sublimations.CLAUSES:
                for coefficients, _operator, _bound in wakfu_sublimations.condition_clauses(
                        part, LEVEL):
                    found |= set(coefficients)
    return found


class AWakfuStatEditedOnTheSpellsPageReadsTheStatesAgainTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')

    def test_every_state_that_reads_an_editable_stat_counts_what_the_solver_counts(self):
        block = wakfu_sublimations.load()
        idx = wakfu_spells_data.index('en')
        base = {key: low for key, (low, _high) in wakfu_criteria.base_values(
            get_structure('wakfu'), XELOR).items() if key in ('ferocity',)}
        families = {state: ident for ident, (state, *_rest) in block.SUBLIMATIONS.items()
                    if stats_read(block.STATES[state]) & set(wakfu_spells_view.SHEET_KEYS)}
        self.assertGreater(len(families), 20)
        for state, ident in sorted(families.items()):
            source = (wakfu_sublimations.SUBLIMATION, ident)
            given = wakfu_sublimations.fight_lines(
                [source], collections.Counter(SHEET) + collections.Counter(base), LEVEL, XELOR)[0]
            worn = make_solution(
                self.char, item_per_slot={}, class_id=XELOR, level=LEVEL, base=base,
                specials={'epic': (ident, state, 1, 1)}, sheet_totals=dict(SHEET),
                states=((('state', state), 1, 1, 1, True, dict(given)),))
            sheet = wakfu_spells_view.sheet_totals(worn, XELOR)
            for deck in ((), (MEMORY,), (MOTIVATION,)):
                for key in sorted(stats_read(block.STATES[state])
                                  & set(wakfu_spells_view.SHEET_KEYS)):
                    for value in EDITS.get(key, OTHER_EDITS):
                        asked = collections.Counter(sheet)
                        asked[key] = value
                        added = wakfu_spells_view.passive_effects(
                            deck, asked, LEVEL, XELOR, idx, worn)[0]
                        bare = collections.Counter(asked)
                        bare.subtract(given)
                        read = collections.Counter(bare)
                        read.update(base)
                        counted = wakfu_sublimations.fight_lines(
                            [source] + [(wakfu_sublimations.PASSIVE, one) for one in deck],
                            read, LEVEL, XELOR)[0]
                        asked.update(added)
                        bare.update(counted)
                        with self.subTest(state=block.STATES[state]['name'], deck=deck,
                                          stat=key, value=value):
                            self.assertEqual({one: bare[one] for one in bare if bare[one]},
                                             {one: asked[one] for one in asked if asked[one]})

    def turn(self, worn):
        """The damage of a set searched without a passive, its deck holding Memory, 6 MP typed."""
        char = make_char(self.owner, level=LEVEL, class_id=XELOR)
        state = (('state', FEATHERWEIGHT_STATE), 1, 1, 4, True, {'final_dmg_in_percent': 2})
        set_minimal_solution(char, make_solution(
            char, class_id=XELOR, item_per_slot={}, sheet_totals=dict(SHEET), passives=(),
            sublimations={'HEAD': (FEATHERWEIGHT, FEATHERWEIGHT_STATE, 1, 1)} if worn else {},
            states=(state,) if worn else ()))
        wakfu_deck.store(char, wakfu_deck.Deck((), (MEMORY,)))
        char.save()
        found = re.search(r'wakfu-turn-value"?><b>([\d,]+)</b>',
                          self.text(self.path('spells', char) + '?s_mp=6'))
        self.assertIsNotNone(found)
        return int(found.group(1).replace(',', ''))

    def test_a_state_the_deck_turns_off_takes_no_damage_away(self):
        self.assertEqual(self.turn(worn=False), self.turn(worn=True))
