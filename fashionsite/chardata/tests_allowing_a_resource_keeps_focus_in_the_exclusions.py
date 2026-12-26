# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Both resource lists offer a named button, even when removing a ban rebuilds every row."""
import re

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class ResourceButtonTests(SimpleTestCase):
    _node = scripts.FailedChangeTests._node

    def test_the_next_resource_or_the_search_takes_focus_after_removal(self):
        tables = scripts._read('templates', 'chardata', 'exclusions_tables.html')
        label = re.search(r'trans "([^"]+)" as allow_resource', tables).group(1)
        shared = scripts._function(tables, 'allowResourceButton').replace(
            '{{ allow_resource|escapejs }}', label)
        for folder, page, name in [('static', 'setup.js', 'resourceRow'),
                                   ('templates', 'exclusions.html', 'createForbiddenResourceEntry')]:
            with self.subTest(page=page):
                row = scripts._function(scripts._read(folder, 'chardata', page), name)
                self.assertEqual(['Allow items made with B <&>', 'C', 'search', 'A'], self._node(
                    shared + '\n' + row + '\nvar makeRow = ' + name + ";\n" + """
                    var keys = ['A', 'B <&>', 'C'], buttons, focused;
                    function $(html) {
                        return {append() { return this; }, text() { return this; }, remove() {},
                            attr(key, value) { if (key === 'aria-label') this.label = value; return this; },
                            click(fn) {
                                if (html.startsWith("<button ") && html.includes("type='button'")) {
                                    this.press = fn;
                                    buttons.push(this);
                                }
                                return this;
                            },
                            closest() { return {rowIndex: buttons.indexOf(this)}; },
                            focus() { focused = keys[buttons.indexOf(this)]; }};
                    }
                    var document = {
                        querySelectorAll: sel => sel === '#table-forbidden-resources button' ? buttons : [],
                        getElementById: id => ({focus() { if (id === 'input-resource-to-forbid') focused = 'search'; }})
                    };
                    function draw() {
                        buttons = [];
                        keys.forEach(key => makeRow({key, name: key, count: null}));
                    }
                    var section = {unforbidResource(key) { keys.splice(keys.indexOf(key), 1); draw(); }};
                    function unforbidResource(resource) {
                        var i = keys.indexOf(resource.key);
                        buttons.splice(i, 1);
                        keys.splice(i, 1);
                    }
                    draw();
                    var label = buttons[1].label;
                    buttons[1].press();
                    var next = focused;
                    buttons[1].press();
                    console.log(JSON.stringify([label, next, focused, keys.join()]));"""))
