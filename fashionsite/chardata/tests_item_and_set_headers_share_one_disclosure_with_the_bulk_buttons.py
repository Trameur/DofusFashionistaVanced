import re
from unittest import skipIf

from django.template.loader import render_to_string
from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_the_setup_stylesheet_support import declared, stylesheet


ACTIONS = """
var bulk = {}, buttonClicks = [];
function header() {
    var expanded = 'false', open = false, finish;
    var button = {attr(key, value) {
        if (value === undefined) return expanded;
        expanded = value;
    }};
    var content = {visible: false, slides: 0,
        stop() { if (finish) { finish(); finish = null; } return this; },
        css() { return this.visible ? 'block' : 'none'; },
        is() { return this.visible; },
        slideDown() { this.slides++; finish = () => { this.visible = true; }; },
        slideUp(ms, done) { this.slides++; finish = () => { this.visible = false; done(); }; },
        slideToggle(ms, done) {
            if (this.visible) this.slideUp(ms, done);
            else this.slideDown(ms);
        }};
    return {next: () => content, find: () => button, css() {},
        parent: () => ({addClass() { open = true; }, removeClass() { open = false; },
                        toggleClass(name, on) { open = on; }}),
        state() { content.stop(); return [expanded, content.visible, open, content.slides]; }};
}
var item = header(), set = header(), headers = [item, set];
function $(target) {
    if (typeof target !== 'string') return target;
    if (target === '.expand-header') return {
        click(handler) { headers.forEach(h => { h.click = handler; }); },
        each(visit) { headers.forEach((h, i) => visit(i, h)); }
    };
    if (target === '.solution-card-toggle') return {click(handler) { buttonClicks.push(handler); }};
    return {click(handler) { bulk[target] = handler; }};
}
eval(process.argv[1]);
var event = {preventDefault() {}, stopPropagation() { this.stopped = true; }};
function pressButton(h) {
    event.stopped = false;
    buttonClicks.forEach(handler => handler.call(h.find(), event));
    if (!event.stopped) h.click(event);
}
var states = [];
item.click();
states.push(item.state(), set.state());
pressButton(item);
pressButton(set);
states.push(item.state(), set.state());
bulk['#expand_button'](event);
states.push(item.state(), set.state());
bulk['#collapse_button'](event);
states.push(item.state(), set.state());
pressButton(item);
pressButton(item);
states.push(item.state());
console.log(JSON.stringify(states));
"""


class CardDisclosureTests(TestCase):

    def test_native_buttons_are_named_and_links_stay_outside_them(self):
        item = render_to_string('chardata/solution_item.html', {'item': {
            'id': 8, 'slot': 'hat', 'localized_name': 'Glass Hat', 'link': '/invented-hat/',
        }})
        set_card = render_to_string('chardata/solution_set.html', {'set_result': {
            'localized_name': 'Glass Set', 'number_of_items': 1, 'total_number_of_items': 2,
            'url': '/invented-set/', 'parts': {},
        }})
        for card, name, link in (
            (item, 'aria-labelledby="item-name-hat"', '/invented-hat/'),
            (set_card, 'aria-label="Glass Set"', '/invented-set/'),
        ):
            with self.subTest(link=link):
                button = re.findall(r'<button\b[^>]*class="solution-card-toggle"[^>]*></button>', card)
                self.assertEqual(1, len(button))
                self.assertIn(name, button[0])
                self.assertIn('type="button"', button[0])
                self.assertIn('aria-expanded="false"', button[0])
                self.assertRegex(card, r'<a\b[^>]*href="' + link + r'"[^>]*>[\s\S]*?</a>')
        empty = render_to_string('chardata/solution_item.html', {'item': {'slot': 'hat'}})
        self.assertNotIn('solution-card-toggle', empty)

    def test_the_disclosure_keeps_the_header_geometry_and_shows_keyboard_focus(self):
        rules = stylesheet('solution.css')
        selector = '.expand-header > .solution-card-toggle'
        for prop, value in (('position', 'absolute'), ('inset', '0'), ('background', 'transparent'),
                            ('pointer-events', 'none')):
            self.assertEqual((value, False), declared(rules, selector, prop))
        self.assertEqual(('2px solid currentColor', False), declared(rules, selector + ':focus-visible', 'outline'))

    @skipIf(NODE is None, 'node is not installed')
    def test_header_native_button_and_bulk_actions_update_the_same_state(self):
        page = _read('templates', 'chardata', 'solution.html')
        start = page.index('function toggle_expand()')
        end = page.index('var stats_base', start)
        bulk_start = page.index('$("#expand_button").click')
        bulk_end = page.index('$(".cancel-popup").click', bulk_start)
        source = page[start:end] + page[bulk_start:bulk_end]
        self.assertEqual([
            ['true', True, True, 1], ['false', False, False, 0],
            ['false', False, False, 2], ['true', True, True, 1],
            ['true', True, True, 3], ['true', True, True, 2],
            ['false', False, False, 4], ['false', False, False, 3],
            ['false', False, False, 6],
        ], run_node(ACTIONS, source, None))
