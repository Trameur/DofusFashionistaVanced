# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Undoing a rune, starting again or resetting on the smithmagic page keeps what the player typed."""
from django.test import TestCase

from chardata.smithmagic_script_for_tests import run_on_smithmagic


class UndoingASmithmagicSessionTests(TestCase):

    def run_page(self, body, **options):
        return run_on_smithmagic(self.client.get('/forgemagie/').content.decode('utf-8'), body, **options)

    def test_undoing_a_throw_keeps_the_prices_the_mode_and_the_targets_set_since(self):
        self.assertEqual([0, {'Rune Vi': 1500}, 20000, 90000, 'real', 60, {}], self.run_page("""
            $('fm-sim-start').click();
            throwRune('vit', 0, 'ec');
            type($('fm-sim-runes-used').querySelector('input'), 1500);
            type($('fm-sim-item-cost'), 20000);
            type($('fm-sim-sale-price'), 90000);
            $('fm-sim-mode-real').click();
            type($('fm-rows').querySelectorAll('input')[3], 60);
            $('fm-sim-undo').click();
            var now = saved();
            return [now.throws, now.runePrices, now.itemCost, now.salePrice, now.mode, line('str').target, now.runesUsed];
        """))

    def test_undoing_a_target_typed_in_the_session_brings_the_earlier_one_back(self):
        self.assertEqual([[60, 1], [40, 1], [40, 0]], self.run_page("""
            $('fm-sim-start').click();
            $('fm-sim-mode-real').click();
            throwRune('vit', 0, 'ec');
            var seen = [], look = function () { seen.push([line('str').target, saved().throws]); };
            type($('fm-sim-rows').querySelectorAll('input')[3], 60, 'change');
            await settled();
            look();
            $('fm-sim-undo').click();
            look();
            $('fm-sim-undo').click();
            look();
            return seen;
        """))

    def test_undoing_an_exotic_throw_takes_its_line_away(self):
        self.assertEqual([['vit', 'str', 'ap'], ['vit', 'str']], self.run_page("""
            $('fm-sim-start').click();
            function keys() { return saved().rows.map(function (row) { return row.key; }); }
            throwRune('ap', 0, 'ec');
            var after = keys();
            $('fm-sim-undo').click();
            return [after, keys()];
        """))

    def test_a_session_started_again_or_reset_comes_back_with_undo(self):
        self.assertEqual([0, 1, None, 1, 20000], self.run_page("""
            $('fm-sim-start').click();
            throwRune('vit', 0, 'ec');
            type($('fm-sim-item-cost'), 20000);
            $('fm-sim-start').click();
            var restarted = saved().throws;
            $('fm-sim-undo').click();
            var back = saved().throws;
            $('fm-sim-reset').click();
            var reset = saved();
            $('fm-sim-undo').click();
            return [restarted, back, reset, saved().throws, saved().itemCost];
        """))
