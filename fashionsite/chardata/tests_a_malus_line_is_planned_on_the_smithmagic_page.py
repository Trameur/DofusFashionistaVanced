# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The smithmagic workbench plans a malus line up to 0 and says why a line stays locked."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase

from chardata.forgemagie_data import get_fm_stats
from chardata.forgemagie_view import LOCALIZED_UI
from chardata.roll_limits import rolls_out_of_reach
from chardata.smithmagic_script_for_tests import run_on_smithmagic
from fashionistapulp.structure import get_structure

PATHS = {'dofus3': '/forgemagie/', 'beta': '/beta/forgemagie/', 'dofus2': '/dofus2/forgemagie/',
         'touch': '/touch/forgemagie/', 'retro': '/retro/forgemagie/'}


def piece(*stats):
    return {'id': 7, 'name': 'Mist Ring', 'level': 100, 'type_name': 'Ring', 'is_weapon': False,
            'is_hunting': False, 'image_url': '/mist.webp', 'stats': [
                {'key': key, 'name': key, 'icon': '', 'value': best, 'min': worst} for key, best, worst in stats]}


CURSED = piece(('vit', 250, 201), ('agi', -30, -40), ('ap', -2, None), ('range', -1, None))
CELLS = """
    function cells(index) {
        return $('fm-rows').children[index].children.slice(4).map(function (cell) { return cell.textContent; });
    }
    function verdict() { return $('fm-verdict').children.map(function (line) { return line.textContent; }); }
    function field(index, column) { return $('fm-rows').children[index].querySelectorAll('input')[column]; }
"""


class AMalusLineOnTheWorkbenchTests(TestCase):

    def run_page(self, body, path='/forgemagie/', **options):
        options.setdefault('item', CURSED)
        return run_on_smithmagic(self.client.get(path).content.decode('utf-8'), CELLS + body, **options)

    def test_a_malus_line_takes_a_roll_and_a_goal_on_every_version(self):
        for version, path in PATHS.items():
            with self.subTest(version=version):
                self.assertEqual([['-30', '-30'], ['-2', '-2'], ['-1', '-1']], self.run_page("""
                    return [1, 2, 3].map(function (index) {
                        return $('fm-rows').children[index].querySelectorAll('input').map(function (input) { return input.value; });
                    });""", path=path))

    def test_the_points_gained_have_a_weight_and_runes(self):
        missing, needed, runes = self.run_page("""
            type(field(1, 0), -40);
            type(field(1, 1), -27);
            return cells(1).slice(1, 4);""")
        self.assertEqual(['0', '6.5'], [missing, needed])
        self.assertIn('Rune', runes)

    def test_a_malus_below_its_best_roll_is_no_sink(self):
        self.assertEqual([True, True], self.run_page("""
            var before = $('fm-totals').children[0].text;
            type(field(1, 0), -40);
            var malus = $('fm-totals').children[0].text;
            type(field(0, 0), 201);
            return [before === malus, malus !== $('fm-totals').children[0].text];"""))

    def test_a_goal_above_the_limit_of_a_malus_is_refused_with_its_own_reason(self):
        texts = LOCALIZED_UI['en']
        said = self.run_page("""
            var seen = [];
            [[1, -1], [1, 5], [2, -1], [2, 0], [3, 0]].forEach(function (asked) {
                var before = field(asked[0], 1).value;
                type(field(asked[0], 1), asked[1]);
                seen.push(verdict());
                type(field(asked[0], 1), before);
            });
            return seen;""")
        for index, name, limit in ((1, 'Agility', 0), (3, 'AP', -1)):
            self.assertEqual(texts['verdict_malus'].replace('%s', name).replace('%d', str(limit)), said[index][0])
        for index in (0, 2, 4):
            self.assertNotIn('Impossible', said[index][0])
        self.assertEqual([1, 2, 2], [len(said[index]) for index in (0, 2, 4)])

    def test_a_typed_roll_never_turns_a_malus_into_a_bonus(self):
        self.assertEqual(['0', '300'], self.run_page("""
            type(field(1, 0), 12);
            type(field(0, 0), 300);
            return [field(1, 0).value, field(0, 0).value];"""))

    def test_a_malus_takes_101_weight_past_its_best_roll_and_the_builds_accept_the_result(self):
        best = {'agi': -30, 'int': -210, 'ap': -2, 'mp': -3, 'range': -1, 'ch': -20}
        half = [0, -8, -1, -2, 0, -1]
        stats = [(key, value, None) for key, value in best.items()]
        for version, path in PATHS.items():
            structure, runes = get_structure(version), get_fm_stats(version)
            item = SimpleNamespace(stats=[(structure.get_stat_by_key(key).id, value) for key, value in best.items()],
                                   stat_ranges={})
            with self.subTest(version=version):
                reached = self.run_page("""
                    return $('fm-rows').children.map(function (row, index) {
                        for (var goal = -210; goal <= 1; goal++) {
                            type(field(index, 1), goal);
                            if (verdict()[0].indexOf('Impossible') === 0) {
                                type(field(index, 1), -210);
                                return goal - 1;
                            }
                        }
                    });""", path=path, item=piece(*stats))
                full = [min(0, value + 101 // runes[key]['density']) for key, value in best.items()]
                self.assertEqual(half if version in ('dofus3', 'beta', 'dofus2') else full, reached)
                self.assertEqual([-1, -2, 0], reached[2:5])
                with patch('chardata.roll_limits.readable_runes', return_value=None):
                    self.assertEqual({}, rolls_out_of_reach(structure, item, dict(zip(best, reached))))

    def test_a_malus_without_a_rune_stays_locked_and_says_so(self):
        runeless = next(key for key, stat in get_fm_stats('dofus3').items() if not stat['tiers'])
        for best, worst, reason in ((-4, -6, 'wb_no_rune'), (6, 4, 'wb_not_mageable')):
            text = self.run_page("return $('fm-rows').children[0].text;", item=piece((runeless, best, worst)))
            self.assertIn('%d (%s)' % (best, LOCALIZED_UI['en'][reason]), text)

    def test_the_new_reasons_are_told_in_each_language(self):
        for key in ('wb_no_rune', 'verdict_malus'):
            self.assertEqual(5, len({texts[key] for texts in LOCALIZED_UI.values()}), key)
        for language, texts in LOCALIZED_UI.items():
            self.assertEqual((1, 1), (texts['verdict_malus'].count('%s'), texts['verdict_malus'].count('%d')), language)
