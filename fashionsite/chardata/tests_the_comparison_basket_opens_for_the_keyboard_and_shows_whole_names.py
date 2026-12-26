# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A keyboard visit ends when focus leaves the basket, even under a stationary pointer."""
from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata.tests_the_setup_stylesheet_support import declared, stylesheet


class BasketTests(SimpleTestCase):
    _node = scripts.FailedChangeTests._node

    def test_tab_opens_the_panel_only_while_focus_is_in_the_basket(self):
        responsive = stylesheet('responsive.css')
        core = stylesheet('modern-core.css')
        panel = ' .compare-cart:focus-within .compare-cart-panel'
        for root in ('html:not(.fm-modern, .fm-enhanced)', 'html.fm-enhanced'):
            self.assertEqual(('block', False), declared(responsive, root + panel, 'display', '(hover: hover)'))
        self.assertEqual(('block', False), declared(core, 'html.fm-modern' + panel, 'display', '(hover:hover)'))
        self.assertEqual(('none', False), declared(core, '.compare-cart-panel', 'display'))
        self.assertEqual(('absolute', False), declared(core, '.compare-cart-panel', 'position'))

    def test_tabbing_past_clear_closes_the_panel_even_with_the_pointer_over_it(self):
        css = stylesheet('responsive.css')
        selector = '.compare-cart.cc-left:not(:focus-within) .compare-cart-panel'
        self.assertEqual(('none', False), declared(css, selector, 'display', '(hover: hover)'))
        tray = scripts._read('static', 'chardata', 'compare_tray.js')
        self.assertEqual([['cc-open'], ['cc-left'], []], self._node("""
            var listeners = {}, window = {addEventListener() {}};
            var document = {readyState: 'loading', addEventListener(k, fn) { listeners[k] = fn; }};
            var classes = new Set(['cc-open']);
            var cart = {classList: {remove: k => classes.delete(k), add: k => classes.add(k)},
                        matches: s => s === ':hover', contains: el => el === clear,
                        addEventListener: document.addEventListener};
            var clear = {closest: s => s === '#compare-cart' ? cart : null};
        """ + tray + """
            listeners.focusout({target: clear, relatedTarget: clear});
            var states = [[...classes]];
            listeners.focusout({target: clear, relatedTarget: {}});
            states.push([...classes]);
            listeners.pointerleave();
            states.push([...classes]);
            console.log(JSON.stringify(states));"""))

    def test_a_long_compound_wraps_beside_a_remove_button_that_cannot_shrink(self):
        core = stylesheet('modern-core.css')
        for prop, value in [('min-width', '0'), ('white-space', 'normal'), ('overflow-wrap', 'anywhere')]:
            self.assertEqual((value, False), declared(core, '.compare-cart-panel .cc-name', prop))
        self.assertEqual(('0 0 auto', False), declared(core, '.compare-cart-panel .cc-x', 'flex'))
