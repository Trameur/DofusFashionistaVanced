# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An exo the solver placed on a piece that removes one point of its stat comes back from our file and from the shared text."""

import json
import pickle

from django.utils import translation

from chardata.char_blobs import read_char_blob
from chardata.complete_build_fixtures import CompleteBuildTestCase
from chardata.lock_forbid import set_stat_overrides
from chardata.piece_additions import fitting_exos
from chardata.solution import get_solution
from chardata.solution_view import _build_share_text
from chardata.wear_conditions import reasons_not_worn
from chardata.worn_additions import held_by
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.structure import get_structure, set_current_game_version


def malus_piece(game, key='range', kind='Hat'):
    structure = get_structure(game)
    stat = structure.get_stat_by_key(key).id
    return next(item for item in structure.types[200][kind]
                if not item.removed and item.ankama_id and dict(item.stats).get(stat) == -1
                and key in fitting_exos(game, item) and not reasons_not_worn(game, item)
                and structure.get_item_name_in_language(item, 'fr'))


class AnExoOnAMalusPieceComesBackTests(CompleteBuildTestCase):

    def worn(self, game, roll=None):
        hat = malus_piece(game)
        char = self._build(game, [hat], 'Iop', 200, {name: 0 for name, _key in STATS_NAMES}, {}, {
            'ap_exo': False, 'mp_exo': False, 'range_exo': True})
        set_current_game_version(game)
        self.addCleanup(set_current_game_version, 'dofus3')
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        minimal.place_transcendences([], [({hat.id}, 'range')])
        self.assertEqual({'hat': (hat.id, 'range')}, minimal.placed_exos)
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        if roll is not None:
            stat = get_structure(game).get_stat_by_key('range').id
            set_stat_overrides(char, {hat.id: {stat: roll}})
        return char, {'placed_exos': (hat.id, 'range')}

    def test_our_file_and_the_shared_text_bring_it_back(self):
        for game in ('dofus3', 'beta', 'dofus2'):
            for roll in (None, -1):
                char, held = self.worn(game, roll)
                with translation.override('en'):
                    shared = _build_share_text(self.client.get('/').wsgi_request, char,
                                               get_solution(char), include_link=False)
                for way, text in (('file', json.dumps(self._export(char))), ('text', shared)):
                    with self.subTest(game=game, roll=roll, way=way):
                        _preview, copied = self.paste(game, text)
                        self.assertEqual(held, self.held_by(copied))
                        self.assertEqual(get_solution(char).get_stats_total()['range'],
                                         get_solution(copied).get_stats_total()['range'])

    def test_a_roll_already_above_the_own_line_leaves_no_room_for_it(self):
        hat = malus_piece('dofus3')
        for rolled, kept in (({}, True), ({'range': -1}, True), ({'range': -2}, True),
                             ({'range': 0}, False)):
            with self.subTest(rolled=rolled):
                found, refused = held_by('dofus3', hat, {'exo': 'range'}, rolled, set())
                self.assertEqual(({'exo': 'range'}, []) if kept else ({}, ['exo']), (found, refused))
