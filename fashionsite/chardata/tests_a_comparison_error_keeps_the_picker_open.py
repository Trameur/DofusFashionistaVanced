# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A comparison opens only when the picker receives a comparison path."""

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class ComparisonPickerTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def test_a_french_error_stays_in_the_picker(self):
        source = scripts._read('templates', 'chardata', 'choose_compare_sets.html')
        self.assertEqual(['picker', 'missing', '/fr/retro/compare_sets/1/2', ''], self._node(
            scripts._function(source, 'onCompareClick') + r"""
                var window = {location: {href: 'picker'}}, error, reply;
                function getCompareLinks() { return ['one']; }
                function setError(text) { error = text; }
                var $ = {ajax: function(call) { reply = call.success; }};
                onCompareClick();
                reply('Erreur\u00a0: missing');
                var first = [window.location.href, error];
                reply('/fr/retro/compare_sets/1/2');
                console.log(JSON.stringify(first.concat([window.location.href, error])));"""))
