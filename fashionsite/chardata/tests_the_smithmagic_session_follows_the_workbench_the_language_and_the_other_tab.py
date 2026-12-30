# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An ongoing smithmagic session follows the exotic lines of the workbench, the reader's language and another tab."""
import json

from django.test import TestCase

from chardata.smithmagic_script_for_tests import run_on_smithmagic


class TheSmithmagicSessionFollowsTests(TestCase):

    def run_page(self, body, path='/forgemagie/', **options):
        return run_on_smithmagic(self.client.get(path).content.decode('utf-8'), body, **options)

    def test_an_exotic_line_added_or_removed_on_the_workbench_reaches_the_session(self):
        self.assertEqual([1, None, [0, 1]], self.run_page("""
            $('fm-sim-start').click();
            function add() { $('fm-exo-select').value = 'ap'; $('fm-exo-add').click(); }
            function remove() { $('fm-rows').querySelector('.fm-remove-btn').click(); }
            add();
            var added = line('ap').target;
            remove();
            var removed = line('ap');
            add();
            throwRune('ap', 0, 'sc');
            remove();
            return [added, removed, [line('ap').target, line('ap').value]];
        """))

    def test_a_line_added_after_a_throw_outlives_the_undo_of_that_throw(self):
        self.assertEqual([0, 0], self.run_page("""
            $('fm-sim-start').click();
            throwRune('vit', 0, 'ec');
            $('fm-exo-select').value = 'ap';
            $('fm-exo-add').click();
            $('fm-sim-undo').click();
            return [saved().throws, line('ap').value];
        """))

    def test_the_names_are_those_of_the_language_the_page_is_read_in(self):
        store = self.run_page("""
            $('fm-sim-start').click();
            type($('fm-sim-meters').querySelector('input'), 0, 'change');
            throwRune('ap', 0, 'ec');
            return store;
        """)
        rows, history = self.run_page("""
            return [$('fm-sim-rows').text, $('fm-sim-history').text];
        """, path='/de/forgemagie/', store=store, lang='de')
        self.assertIn('Vitalität', rows)
        self.assertNotIn('Vitality', rows + history)
        self.assertNotIn('Strength', rows + history)

    def test_a_throw_made_in_another_tab_shows_in_this_one(self):
        self.assertEqual([1, 2], self.run_page("""
            $('fm-sim-start').click();
            var key = Object.keys(store)[0], other = saved();
            other.throws = 1;
            store[key] = JSON.stringify(other);
            windowEvents.storage({key: 'another'});
            windowEvents.storage({key: key});
            var shown = Number($('fm-sim-meters').querySelector('.fm-sim-meter-value').textContent);
            throwRune('vit', 0, 'ec');
            return [shown, saved().throws];
        """))

    def test_the_odds_follow_the_sink_typed_and_the_chosen_rune_stays(self):
        self.assertEqual([True, 'vit|2', 'none'], self.run_page("""
            $('fm-sim-start').click();
            pick('vit', 2);
            var before = $('fm-sim-chance').textContent;
            type($('fm-sim-meters').querySelector('input'), 50, 'change');
            return [before !== $('fm-sim-chance').textContent, $('fm-sim-rune-select').value,
                    $('fm-sim-stop').style.display];
        """))

    def test_the_rune_the_player_picked_stays_when_nothing_is_suggested(self):
        self.assertEqual('str|1', self.run_page("""
            $('fm-sim-start').click();
            pick('str', 1);
            $('fm-sim-mode-real').click();
            return $('fm-sim-rune-select').value;
        """))

    def test_points_lost_below_the_goal_are_a_goal_again(self):
        first, after = self.run_page("""
            $('fm-sim-start').click();
            $('fm-sim-mode-real').click();
            var first = $('fm-sim-suggestion').text;
            type($('fm-sim-rows').querySelectorAll('input')[2], 33, 'change');
            await settled();
            return [first, $('fm-sim-suggestion').text];
        """)
        self.assertNotEqual(first, after)
        self.assertIn('Rune', after)


class TheSmithmagicSuggestionTests(TestCase):

    def run_page(self, body, **options):
        return run_on_smithmagic(self.client.get('/forgemagie/').content.decode('utf-8'), body, **options)

    def test_the_rune_that_erodes_a_line_never_raises_that_line(self):
        self.assertNotEqual('str', self.run_page("""
            $('fm-sim-start').click();
            $('fm-sim-rows').querySelectorAll('.fm-sac-btn')[1].onclick();
            return $('fm-sim-rune-select').value.split('|')[0];
        """))

    def test_a_transcended_item_takes_no_more_rune_and_shows_no_stop(self):
        self.assertEqual([True, True, 'none', 0], self.run_page("""
            $('fm-sim-start').click();
            $('fm-trans-stat').value = 'cha';
            $('fm-trans-stat').fire('change');
            var rune = $('fm-trans-options').children[0];
            var button = rune.attributes.role === 'button' && rune.tabIndex === 0;
            rune.press('Enter');
            return [button && saved().locked, $('fm-sim-record-sc').disabled, $('fm-sim-stop').style.display, saved().throws];
        """))

    def test_an_exotic_line_already_on_the_piece_asks_for_nothing(self):
        warned = """return $('fm-verdict').children.length;"""
        self.assertEqual(1, self.run_page(warned, rolls={'ap': 1}))
        self.assertEqual(2, self.run_page(
            "type($('fm-rows').querySelectorAll('input')[4], 0);" + warned, rolls={'ap': 1}))
