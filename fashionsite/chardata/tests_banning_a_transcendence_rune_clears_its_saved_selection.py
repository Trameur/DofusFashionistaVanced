from django.test import TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class RuneChoiceTests(TestCase):

    _node = scripts.FailedChangeTests._node

    def test_only_a_confirmed_ban_resets_the_value_the_label_and_the_fallback(self):
        page = scripts._read('templates', 'chardata', 'solution.html')
        start = page.index('$(".solution-additions-bar").change')
        bars = page[start:page.index('$(".item-external-link").click', start)]
        self.assertEqual([['7', '7', 'Wind'], ['', '', 'Automatic'], ['', '', 'Automatic']], self._node("""
            var change, accept, decline, checked, state = {bar: 'transcendence', item: 81, slot: 'hat'};
            var select = {
                value: '7', kept: '7', label: 'Wind',
                val(value) { this.value = value; return this; },
                data(key, value) { this[key] = value; return this; },
                siblings() { return {text(value) { select.label = value; }}; },
                find() { return {text() { return select.value ? 'Wind' : 'Automatic'; }}; }
            };
            var box = {
                closest() { return this; },
                prop(key, value) { if (arguments.length > 1) checked = value; return checked; },
                data(key, value) { if (arguments.length > 1) state[key] = value; return state[key]; }
            };
            function $(selector) {
                if (typeof selector !== 'string') return selector;
                return {
                    change(fn) { change = fn; },
                    each(fn) {
                        if (selector.includes('data-item="81"') && selector.includes('data-field="transcendence"'))
                            fn.call(select);
                    }
                };
            }
            function queueSlotChange(container, send) { send(); }
            function postSlotChange(url, data, ok) { accept = ok; return {fail(fn) { decline = fn; }}; }
            function sayNotSaved() {}
            function bar(value, success) {
                checked = value;
                change.call(box);
                if (success) accept(); else decline({});
                return [select.value, select.kept, select.label];
            }
        """ + scripts._function(page, 'showAddition') + bars + """
            console.log(JSON.stringify([bar(true, false), bar(true, true), bar(false, true)]));
        """))
