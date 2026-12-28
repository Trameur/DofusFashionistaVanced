# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The one exo point of a stat shows on a single malus line, with one badge, and the total, the shared text and the exports say the same."""

import json
import pickle
import re

from django.template.loader import render_to_string
from django.utils import translation

from chardata.char_blobs import read_char_blob
from chardata.complete_build_fixtures import CompleteBuildTestCase
from chardata.dofusbook_export_view import _norm_lines, _norm_slots, _worn_items
from chardata.lock_forbid import set_stat_overrides
from chardata.piece_additions import fitting_exos
from chardata.solution import get_solution
from chardata.solution_result import SolutionResult, stat_sources
from chardata.solution_view import _build_share_text
from chardata.wear_conditions import reasons_not_worn
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.exo_options import takes_an_exo
from fashionistapulp.structure import get_structure, set_current_game_version

PLACING = ('dofus3', 'beta', 'dofus2')


class TheExoPointOnAMalusTests(CompleteBuildTestCase):

    def use(self, game):
        set_current_game_version(game)
        self.addCleanup(set_current_game_version, 'dofus3')
        self.stat = get_structure(game).get_stat_by_key('range').id

    def piece(self, game, kind, fits):
        structure = get_structure(game)
        return next(item for level in sorted(structure.types, reverse=True)
                    for item in structure.types[level][kind]
                    if not item.removed and item.ankama_id and takes_an_exo(structure, item)
                    and fits(dict(item.stats).get(self.stat, 0))
                    and structure.get_item_name_in_language(item, 'fr')
                    and (game not in PLACING or 'range' in fitting_exos(game, item))
                    and not reasons_not_worn(game, item))

    def piece_or_none(self, game, kind, fits):
        try:
            return self.piece(game, kind, fits)
        except StopIteration:
            return None

    def worn(self, game, items, placed=None, typed=None, by_option=False):
        char = self._build(game, items, 'Iop', 200, {name: 0 for name, _key in STATS_NAMES}, {}, {
            'ap_exo': False, 'mp_exo': False, 'range_exo': by_option or placed is not None})
        set_current_game_version(game)
        if placed is not None:
            minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
            minimal.place_transcendences([], [({placed.id}, 'range')])
            char.minimal_solution = pickle.dumps(minimal)
            char.save()
        set_stat_overrides(char, {item.id: {self.stat: value} for item, value in (typed or {}).items()})
        return char

    def card(self, solution, item):
        """(range shown on the card, its exo badges)"""
        with translation.override('en'):
            piece = next(found for found in SolutionResult(solution).get_params()['all_items']
                         if found.id == item.id)
            html = render_to_string('chardata/solution_item.html', {'item': piece})
        lines = [int(line.text.split()[0]) for line in piece.stats_lines
                 if line.text.endswith(' Range')]
        return (lines[0] if lines else None), [badge for badge in ('Exo', 'Exo Range')
                                               if '>%s</span>' % badge in html]

    @staticmethod
    def page_state(solution):
        return json.loads(SolutionResult(solution).get_params().get('piece_exos_json', 'null'))

    def text(self, char, solution):
        with translation.override('en'):
            return _build_share_text(self.client.get('/').wsgi_request, char, solution, include_link=False)

    def sent(self, char, item):
        """The piece as our file writes it."""
        for entry in self._export(char)['items']:
            if (entry['id'] if isinstance(entry, dict) else entry) == item.ankama_id:
                return entry
        raise AssertionError('%s is not in the file' % item.name)

    def test_a_placed_exo_takes_one_point_off_the_line(self):
        for game in PLACING:
            self.use(game)
            for fits in (lambda value: value == -1, lambda value: value < -1):
                hat = next((found for kind in ('Hat', 'Cloak', 'Belt', 'Boots', 'Amulet')
                            for found in [self.piece_or_none(game, kind, fits)] if found), None)
                if hat is None:
                    continue
                own = dict(hat.stats)[self.stat]
                for typed in ({}, {hat: own + 1}):
                    with self.subTest(game=game, own=own, typed=bool(typed)):
                        solution = get_solution(self.worn(game, [hat], hat, typed))
                        self.assertEqual((own + 1, ['Exo Range']), self.card(solution, hat))
                        self.assertEqual(own + 1, solution.get_stats_gear()['range'])

    def test_a_placed_exo_on_a_piece_without_the_line_adds_no_line(self):
        for game in PLACING:
            self.use(game)
            hat = self.piece(game, 'Hat', lambda value: value == 0)
            with self.subTest(game=game):
                self.assertEqual((None, ['Exo Range']),
                                 self.card(get_solution(self.worn(game, [hat], hat)), hat))

    def test_a_typed_point_shows_only_on_the_piece_that_gives_it(self):
        for game in PLACING:
            self.use(game)
            cloak = self.piece(game, 'Cloak', lambda value: value == -1)
            malus = self.piece(game, 'Hat', lambda value: value == -1)
            plain = self.piece(game, 'Hat', lambda value: value == 0)
            for hat, placed, typed, held in ((malus, malus, {cloak: 0}, 0),
                                             (malus, None, {malus: 0, cloak: 0}, 0),
                                             (plain, None, {plain: 1, cloak: 0}, 1)):
                with self.subTest(game=game, hat=dict(hat.stats).get(self.stat), placed=bool(placed)):
                    char = self.worn(game, [hat, cloak], placed, typed)
                    solution = get_solution(char)
                    self.assertEqual((held, ['Exo Range'] if placed else ['Exo']), self.card(solution, hat))
                    self.assertEqual((-1, []), self.card(solution, cloak))
                    self.assertEqual(held - 1, solution.get_stats_gear()['range'])
                    if placed:
                        self.assertEqual(['%s, exo' % hat.name], [
                            line['label'] for line in stat_sources(solution)['range']
                            if line['kind'] == 'exo'])
                    self.assertEqual(['Exo: Range 1' if placed else '%+d Range' % held], re.findall(
                        '^  (.*Range.*)$', self.text(char, solution), re.MULTILINE))
                    self.assertEqual(cloak.ankama_id, self.sent(char, cloak))
                    structure = get_structure(game)
                    slots, _staying = _norm_slots(_worn_items(solution), game)
                    lines, unplaced, _shiny = _norm_lines(char, solution, slots, structure)
                    self.assertEqual(held - 1, sum(found.get(self.stat, 0) for found in lines.values())
                                     + unplaced.get('range', 0))

    def test_our_file_writes_a_doubled_exo_once(self):
        for game in PLACING:
            self.use(game)
            hat = self.piece(game, 'Hat', lambda value: value == -1)
            with self.subTest(game=game):
                char = self.worn(game, [hat], hat, {hat: 0})
                self.assertEqual({'id': hat.ankama_id, 'exo': 'range'}, self.sent(char, hat))
                _preview, copied = self.paste(game, json.dumps(self._export(char)))
                self.assertEqual({'placed_exos': (hat.id, 'range')}, self.held_by(copied))

    def test_the_page_opens_with_the_points_its_total_counts(self):
        self.use('dofus3')
        hat = self.piece('dofus3', 'Hat', lambda value: value == -1)
        cloak = self.piece('dofus3', 'Cloak', lambda value: value == -1)
        typed = self.page_state(get_solution(self.worn('dofus3', [hat, cloak], None, {cloak: 0})))
        self.assertEqual(({'ap': 0, 'mp': 0, 'range': 1}, {'range': 'cloak'}, [], {str(cloak.id): ['range']}),
                         (typed['points'], typed['holders'], typed['placed'], typed['typed']))
        placed = self.page_state(get_solution(self.worn('dofus3', [hat, cloak], hat, {cloak: 0})))
        self.assertEqual(({'range': 'hat'}, ['range'], True),
                         (placed['holders'], placed['placed'], placed['on_pieces']))

    def malus_pieces(self, game):
        pieces = [found for found in (self.piece_or_none(game, kind, lambda value: value < 0)
                                      for kind in ('Hat', 'Cloak', 'Belt', 'Boots', 'Amulet')) if found][:2]
        return {item: dict(item.stats)[self.stat] for item in pieces}

    def test_retro_keeps_every_typed_point(self):
        self.use('retro')
        own = self.malus_pieces('retro')
        self.assertTrue(own)
        solution = get_solution(self.worn('retro', list(own), None, {item: value + 1 for item, value in own.items()}))
        self.assertIsNone(self.page_state(solution))
        for item in own:
            self.assertEqual((own[item] + 1, ['Exo']), self.card(solution, item))

    def test_a_point_given_by_an_option_leaves_the_malus_of_every_piece(self):
        for game in PLACING + ('touch',):
            self.use(game)
            own = self.malus_pieces(game)
            with self.subTest(game=game):
                self.assertTrue(own)
                typed = {item: value + 1 for item, value in own.items()}
                solution = get_solution(self.worn(game, list(own), None, typed, by_option=True))
                for item, value in own.items():
                    self.assertEqual((value, []), self.card(solution, item))
                self.assertEqual(sum(own.values()) + 1, solution.get_stats_gear()['range'])
                with translation.override('en'):
                    self.assertEqual(['Exotic bonus'], [line['label'] for line in stat_sources(solution)['range']
                                                        if line['kind'] == 'exo'])

    def test_the_breakdown_names_the_piece_of_a_typed_point_that_counts(self):
        for game in PLACING + ('touch',):
            self.use(game)
            item, value = next(iter(self.malus_pieces(game).items()))
            with self.subTest(game=game):
                solution = get_solution(self.worn(game, [item], None, {item: value + 1}))
                with translation.override('en'):
                    lines = [line for line in stat_sources(solution)['range'] if line['kind'] == 'exo']
                self.assertEqual([('%s, exo' % item.name, 1)], [(line['label'], line['value']) for line in lines])
                self.assertEqual((value + 1, ['Exo']), self.card(solution, item))

    def test_touch_shows_a_typed_point_on_one_piece(self):
        self.use('touch')
        own = self.malus_pieces('touch')
        self.assertTrue(own)
        solution = get_solution(self.worn('touch', list(own), None, {item: value + 1 for item, value in own.items()}))
        shown = [self.card(solution, item) for item in own]
        self.assertEqual(solution.get_stats_gear()['range'], sum(value for value, _badges in shown))
        self.assertEqual(1, sum(badges == ['Exo'] for _value, badges in shown))

    def test_the_page_gets_what_each_total_loses_to_its_cap(self):
        for game in PLACING + ('touch',):
            self.use(game)
            with self.subTest(game=game):
                hat = self.piece(game, 'Hat', lambda value: value == 0)
                solution = get_solution(self.worn(game, [hat], None, {hat: 1}))
                solution.input['base_stats_by_attr']['Range'] = 7
                solution.calculate_stats()
                self.assertEqual(6, solution.get_stats_total()['range'])
                self.assertEqual({'cap': 6, 'over': 2},
                                 json.loads(SolutionResult(solution).get_params()['stat_caps_json'])['range'])
