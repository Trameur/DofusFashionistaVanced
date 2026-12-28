# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class SentOnceTests(SimpleTestCase):
    def test_a_second_press_sends_nothing_until_the_page_is_shown_again_or_the_wait_ends(self):
        source = scripts._read('static', 'chardata', 'wakfu-setup.js')
        self.assertIn('    sendOnce();', source)
        self.assertEqual(
            [True, False, True, False, True], scripts.FailedChangeTests._node(
                self, scripts._function(source, 'sendOnce') + """
                var on = {}, end;
                var form = {addEventListener: function(name, fn) { on[name] = fn; }};
                var window = form;
                function setTimeout(fn) { end = fn; return 0; }
                function clearTimeout() {}
                function sent() {
                    var goes = true;
                    on.submit({preventDefault: function() { goes = false; }});
                    return goes;
                }
                sendOnce();
                var seen = [sent(), sent()];
                on.pageshow({persisted: true});
                seen.push(sent(), sent());
                end();
                seen.push(sent());
                console.log(JSON.stringify(seen));"""))
