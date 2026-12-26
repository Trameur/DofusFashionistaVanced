from django.test import TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class RemovalTests(TestCase):

    _node = scripts.FailedChangeTests._node

    def test_unlock_is_a_named_button_and_returns_to_choose(self):
        row = scripts._read('templates', 'chardata', 'inclusions_row.html')
        self.assertRegex(row, r'<button type="button"[^>]*id="button-remove-{{select_name}}"[^>]*aria-label="[^"]+"')
        source = scripts._read('static', 'chardata', 'setup.js')
        start = source.index("byId('button-remove-' + slot).on")
        handler = source[start:source.index("byId('stat-override-link-' + slot).on", start)]
        self.assertEqual(['hat', 'button-add-hat'], self._node("""
            var slot = 'hat', pendingPicks = {}, seen = [], click, button = {};
            var document = {activeElement: button}, section = {unlock(key) { seen.push(key); }};
            function byId(id) { return {
                on(event, fn) { click = fn; },
                trigger(event) { if (event === 'focus') seen.push(id); }
            }; }
        """ + handler + """
            click.call(button);
            console.log(JSON.stringify(seen));
        """))

    def test_allowing_an_item_focuses_the_next_then_previous_button_then_the_input(self):
        source = scripts._read('static', 'chardata', 'setup.js')
        self.assertEqual(['button', 'Remove Cloud hood', 3, 1, 'input'], self._node("""
            var cross = 'icon', seen = [], index, buttons = [1, 2, 3].map(function(id) {
                return {focus() { seen.push(id); }};
            });
            var section = {unforbid() { buttons.splice(index, 1); }};
            var document = {getElementById(id) {
                if (id === 'input-item-to-forbid') return {focus() { seen.push('input'); }};
            }};
            function gettext(text) { return text; }
            function $(html) { return {
                tag: html.startsWith("<button type='button'") ? 'button' : 'image',
                attr(key, value) { if (key === 'aria-label') this.label = value; return this; },
                append() { return this; }, on(event, fn) { this.press = fn; return this; },
                closest(tag) { return tag === 'tr' ? {rowIndex: index} : {querySelectorAll() { return buttons; }}; }
            }; }
        """ + scripts._function(source, 'crossFor') + """
            var button = crossFor({id: 4, name: 'Cloud hood'});
            seen.push(button.tag, button.label);
            index = 1; button.press(); button.press();
            index = 0; button.press();
            console.log(JSON.stringify(seen));
        """))
