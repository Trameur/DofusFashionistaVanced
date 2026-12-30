# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""In a smithmagic session a malus line rises to 0, pays only for what is past its best roll and keeps its natural minimum."""
from django.test import TestCase

from chardata.smithmagic_script_for_tests import run_on_smithmagic
from chardata.tests_a_malus_line_is_planned_on_the_smithmagic_page import CURSED, piece

ALONE = piece(('agi', -5, -8))
CHANCE = "function odds() { return $('fm-sim-chance').textContent; }"


class AMalusLineInASessionTests(TestCase):

    def run_page(self, body, path='/forgemagie/', **options):
        options.setdefault('item', CURSED)
        return run_on_smithmagic(self.client.get(path).content.decode('utf-8'), CHANCE + body, **options)

    def test_a_rune_raises_the_malus_and_stops_at_zero(self):
        self.assertEqual([-20, -10, 0, 0, 3], self.run_page("""
            $('fm-sim-start').click();
            var seen = [];
            for (var i = 0; i < 4; i++) { throwRune('agi', 2, 'sc'); seen.push(line('agi').value); }
            return seen.concat(saved().throws);"""))

    def test_a_rune_larger_than_what_is_left_cancels_the_malus(self):
        self.assertEqual(0, self.run_page("""
            $('fm-sim-start').click();
            throwRune('agi', 2, 'sc');
            return line('agi').value;""", item=ALONE))

    def test_an_action_point_malus_gives_one_point_back_and_no_more(self):
        self.assertEqual([-1, -1, 0, 0], self.run_page("""
            $('fm-sim-start').click();
            var seen = [];
            throwRune('ap', 0, 'sc'); seen.push(line('ap').value);
            throwRune('ap', 0, 'sc'); seen.push(line('ap').value);
            throwRune('range', 0, 'sc'); seen.push(line('range').value);
            throwRune('range', 0, 'sc'); seen.push(line('range').value);
            return seen;"""))

    def test_the_odds_fall_as_the_malus_passes_its_best_roll(self):
        worst, best, past, last = self.run_page("""
            function chance(value) { type($('fm-sim-rows').querySelectorAll('input')[2], value, 'change'); }
            $('fm-sim-mode-real').click();
            $('fm-sim-start').click();
            $('fm-sim-mode-real').click();
            var seen = [];
            for (var value of [-40, -31, -20, -1]) {
                chance(value);
                await settled();
                pick('agi', 0);
                seen.push(parseInt(odds().match(/~(\\d+)%/)[1], 10));
            }
            return seen;""")
        self.assertGreater(worst, best)
        self.assertGreater(best, past)
        self.assertGreater(past, last)

    def test_a_failure_takes_only_what_is_past_the_best_roll_first(self):
        self.assertEqual([-30, 225, 0], self.run_page("""
            $('fm-sim-start').click();
            throwRune('agi', 2, 'sc');
            throwRune('int', 2, 'ec');
            return [line('agi').value, line('vit').value, saved().sink];"""))

    def test_the_other_lines_pay_before_a_malus_leaves_its_best_roll(self):
        agility, vitality = self.run_page("""
            $('fm-sim-start').click();
            for (var i = 0; i < 4; i++) throwRune('int', 2, 'ec');
            return [line('agi').value, line('vit').value];""")
        self.assertEqual(-30, agility)
        self.assertEqual(50, vitality)

    def test_a_malus_never_falls_below_its_natural_minimum_nor_fills_the_sink(self):
        self.assertEqual([-8, 0], self.run_page("""
            $('fm-sim-start').click();
            for (var i = 0; i < 3; i++) throwRune('int', 2, 'ec');
            return [line('agi').value, saved().sink];""", item=ALONE))

    def test_a_fixed_malus_never_falls(self):
        self.assertEqual(-1, self.run_page("""
            $('fm-sim-start').click();
            throwRune('int', 2, 'ec');
            return line('range').value;""", item=piece(('range', -1, None))))

    def test_only_the_part_past_the_best_roll_can_be_sacrificed(self):
        self.assertEqual([0, 1, 'fm-warn', -30, 0], self.run_page("""
            $('fm-sim-start').click();
            function cuts() { return $('fm-sim-rows').children[0].querySelectorAll('.fm-sac-btn'); }
            var seen = [cuts().length];
            throwRune('agi', 2, 'sc');
            seen.push(cuts().length);
            cuts()[0].onclick();
            seen.push($('fm-sim-rows').children[0].children[3].className);
            for (var i = 0; i < 5; i++) throwRune('int', 0, 'ec');
            return seen.concat(line('agi').value, cuts().length);""", item=piece(('agi', -30, -40))))

    def test_undoing_a_rune_brings_the_malus_back(self):
        self.assertEqual([-20, -30], self.run_page("""
            $('fm-sim-start').click();
            throwRune('agi', 2, 'sc');
            var raised = line('agi').value;
            $('fm-sim-undo').click();
            return [raised, line('agi').value];"""))

    def test_a_goal_on_a_malus_is_shown_advised_and_reached(self):
        shown, advised, left, stop, done = self.run_page("""
            type($('fm-rows').children[0].querySelectorAll('input')[1], 0);
            $('fm-sim-start').click();
            var row = $('fm-sim-rows').children[0];
            var seen = [row.children[2].text.trim(), $('fm-sim-rune-select').value.split('|')[0], row.children[3].textContent];
            throwRune('agi', 2, 'sc');
            return seen.concat($('fm-sim-stop').style.display, $('fm-sim-suggestion').querySelectorAll('.fm-sim-done').length);
            """, item=ALONE)
        self.assertEqual(['0', 'agi', '5', 'block', 1], [shown, advised, left, stop, done])

    def test_a_roll_typed_in_the_real_mode_stops_at_zero(self):
        self.assertEqual(0, self.run_page("""
            $('fm-sim-start').click();
            $('fm-sim-mode-real').click();
            type($('fm-sim-rows').querySelectorAll('input')[0], 4, 'change');
            return line('agi').value;""", item=ALONE))

    def test_a_session_saved_without_its_malus_lines_finds_them_again(self):
        store = self.run_page("""
            $('fm-sim-start').click();
            throwRune('vit', 0, 'ec');
            var kept = saved();
            kept.rows = kept.rows.filter(function (row) { return row.key === 'vit'; });
            kept.rows.push({key: 'range', name: 'range', max: 0, start: 0, value: 1, target: 1, exo: true});
            store[Object.keys(store)[0]] = JSON.stringify(kept);
            return store;""")
        self.assertEqual([1, -30, -40, -2, 0, 0, False], self.run_page("""
            throwRune('vit', 0, 'ec');
            $('fm-sim-undo').click();
            return [saved().throws, line('agi').value, line('agi').min, line('ap').value,
                    line('range').value, line('range').target, line('range').exo];""", store=store))

    def test_an_over_on_a_malus_bars_a_transcendence_rune(self):
        self.assertEqual([0, 1], self.run_page("""
            $('fm-sim-start').click();
            $('fm-trans-stat').value = 'cha';
            $('fm-trans-stat').fire('change');
            function open() { return $('fm-trans-options').children.filter(function (rune) { return rune.attributes.role === 'button'; }).length; }
            throwRune('agi', 0, 'sc');
            var barred = open();
            $('fm-sim-undo').click();
            return [barred, Math.min(1, open())];"""))
