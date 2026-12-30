# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A malus point weighs half a point of its stat where the client says so, the last one a full point."""
import json
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, TestCase

from chardata.forgemagie_data import (FULL_WEIGHT_MALUSES, get_fm_stats, get_malus_ceiling,
                                      get_malus_weight)
from chardata.forgemagie_view import LOCALIZED_UI
from chardata.piece_additions import EXO_KEYS
from chardata.smithmagic_script_for_tests import run_on_smithmagic
from chardata.tests import itemscraper_module
from chardata.tests_a_malus_line_is_planned_on_the_smithmagic_page import CELLS, PATHS, piece
from fashionistapulp.transcendence import load_malus_weights

HALVED = ('dofus3', 'beta', 'dofus2')


class TheWeightOfAMalusPointTests(SimpleTestCase):

    def test_the_client_halves_every_malus_that_has_a_rune_of_the_same_effect(self):
        for version in HALVED:
            weights, stats = load_malus_weights(version), get_fm_stats(version)
            self.assertGreater(len(weights), 40, version)
            for key in set(weights) - {'dam'}:
                self.assertEqual(stats[key]['density'], 2 * weights[key], (version, key))

    def test_the_stats_of_an_exo_and_the_versions_without_a_rate_keep_the_full_weight(self):
        self.assertEqual(sorted(EXO_KEYS), sorted(FULL_WEIGHT_MALUSES))
        for version in PATHS:
            for key, stat in get_fm_stats(version).items():
                if version not in HALVED or key in EXO_KEYS:
                    self.assertEqual(stat['density'], get_malus_weight(version, key), (version, key))

    def test_the_last_point_counts_full_in_the_limit(self):
        self.assertEqual([0, -1, -1, -10], [get_malus_ceiling('dofus3', 'ch', best) for best in (-19, -20, -21, -30)])
        self.assertEqual([0, -1], [get_malus_ceiling('retro', 'str', best) for best in (-101, -102)])

    def test_the_generator_reads_the_rate_of_the_effect_that_removes_the_stat(self):
        effects = [{'id': 10, 'descriptionId': 1, 'effectPowerRate': 4, 'oppositeId': 11, 'operator': '-'},
                   {'id': 11, 'descriptionId': 2, 'effectPowerRate': -1.5, 'oppositeId': 10, 'operator': '+'},
                   {'id': 12, 'descriptionId': 2, 'effectPowerRate': 500, 'oppositeId': 0},
                   {'id': 13, 'descriptionId': 3, 'effectPowerRate': 0.25, 'oppositeId': 14},
                   {'id': 14, 'descriptionId': 4, 'effectPowerRate': 0.5, 'oppositeId': 13},
                   {'id': 15, 'descriptionId': 5, 'effectPowerRate': 0, 'oppositeId': 16},
                   {'id': 16, 'descriptionId': 6, 'effectPowerRate': 3, 'oppositeId': 15}]
        texts = {'1': '#1{~1~2 to }#2 Wisdom', '2': '-#1{~1~2 to -}#2 Wisdom', '3': '-#1{~1~2 to -}#2 Pods',
                 '4': '#1{~1~2 to }#2 Pods', '5': '-#1{~1~2 to -}#2 Power', '6': '#1{~1~2 to }#2 Power'}
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'effects.json').write_text(json.dumps(effects), encoding='utf-8')
            for language in ('en', 'fr'):
                Path(folder, '%s.json' % language).write_text(json.dumps({'entries': texts}), encoding='utf-8')
            self.assertEqual({'pod': 0.25, 'wis': 1.5},
                             itemscraper_module('store_transcendence_runes').malus_weights(folder))


class TheWeightOfAMalusPointOnThePageTests(TestCase):

    def run_page(self, body, path='/forgemagie/', **options):
        return run_on_smithmagic(self.client.get(path).content.decode('utf-8'), CELLS + body, **options)

    def test_the_workbench_counts_the_last_point_full(self):
        for version, weights in (('dofus3', ['5', '45', '55']), ('dofus2', ['5', '45', '55']),
                                 ('touch', ['10', '90', '100'])):
            with self.subTest(version=version):
                self.assertEqual(weights, self.run_page("""
                    type(field(0, 1), -1);
                    var nearly = cells(0);
                    type(field(0, 1), 0);
                    return [nearly[0], nearly[2], cells(0)[2]];""", path=PATHS[version], item=piece(('ch', -10, None))))

    def test_a_critical_is_needed_from_30_weight_past_the_best_roll_counted_in_malus_points(self):
        self.assertEqual([1, 2], self.run_page("""
            return [-5, -4].map(function (goal) {
                type(field(0, 1), goal);
                return verdict().length;
            });""", item=piece(('ch', -10, None))))

    def test_a_loss_takes_the_last_point_at_full_weight_then_two_points_for_the_weight_of_one(self):
        self.assertEqual([0, -1, -3, 0], self.run_page("""
            $('fm-sim-start').click();
            var seen = [];
            throwRune('agi', 2, 'sc'); seen.push(line('agi').value);
            throwRune('str', 0, 'ec'); seen.push(line('agi').value);
            throwRune('str', 0, 'ec'); seen.push(line('agi').value);
            return seen.concat(saved().sink);""", item=piece(('agi', -5, None), ('str', 30, 1))))

    def test_the_help_tells_the_half_weight_only_where_the_client_gives_it(self):
        self.assertEqual(5, len({texts['how_malus_half'] for texts in LOCALIZED_UI.values()}))
        for version, path in PATHS.items():
            page = self.client.get(path).content.decode('utf-8')
            self.assertEqual(version in HALVED, LOCALIZED_UI['en']['how_malus_half'] in page, version)
