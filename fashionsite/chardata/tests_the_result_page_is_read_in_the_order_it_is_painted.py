# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""In the redesign the blocks painted below the pieces also follow them in the page, for the keyboard and a reader."""
import os
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'solution.html')


class PaintedOrderTests(SimpleTestCase):

    def order(self, redesign):
        with open(PAGE, encoding='utf-8') as handle:
            page = handle.read()
        code = re.search(r'function fmSolReadingOrder\(\)\{.*?\n    \}\n', page.replace('\r\n', '\n'), re.S).group()
        return run_script(self, """
            var nodes = [['head', 0], ['banner', 31], ['script', 40], ['help', 30], ['notice', 2],
                         ['table', 5], ['comments', 35]].map(function(one) {
                return {name: one[0], order: one[1], matches() { return one[0] === 'script'; },
                        querySelector() { return null; },
                        after(node) {
                            nodes.splice(nodes.indexOf(node), 1);
                            nodes.splice(nodes.indexOf(this) + 1, 0, node);
                        }};
            });
            var parent = {get children() { return nodes; }};
            nodes.forEach(function(node) { node.parentNode = parent; });
            var getComputedStyle = function(node) { return {order: String(node.order)}; };
            var document = {
                querySelector() { return nodes.find(function(node) { return node.name === 'table'; }); },
                documentElement: {classList: {contains() { return %s; }}}};
            %s
            fmSolReadingOrder();
            return nodes.map(function(node) { return node.name; });""" % ('true' if redesign else 'false', code))

    def test_the_redesign_puts_the_lower_blocks_after_the_pieces(self):
        self.assertEqual(['head', 'script', 'notice', 'table', 'help', 'banner', 'comments'], self.order(True))

    def test_the_other_designs_keep_their_order(self):
        self.assertEqual(['head', 'banner', 'script', 'help', 'notice', 'table', 'comments'], self.order(False))
