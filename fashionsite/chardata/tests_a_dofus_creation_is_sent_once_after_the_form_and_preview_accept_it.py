from django.test import TestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_the_setup_script_adds_the_touched_fields_only_when_the_submit_goes_through import WORLD
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class CreationTests(TestCase):
    def test_a_refusal_history_and_the_timeout_all_allow_another_submit(self):
        page = _read('templates', 'chardata', 'projdetails.html')
        self.assertIn("guardCreation(document.getElementById('main_form'))", page)
        self.assertEqual([False, False, True, False, True, False, 15000, True], run_script(
            self, WORLD + _function(page, 'guardCreation') + """
            var on = {}, end, delay;
            var form = {addEventListener: function(name, fn) { on[name] = fn; }};
            window.addEventListener = form.addEventListener;
            function setTimeout(fn, ms) { end = fn; delay = ms; return 0; }
            function clearTimeout() {}
            function send(invalid) {
                var event = {defaultPrevented: submit(invalid).blocked,
                             preventDefault: function() { this.defaultPrevented = true; }};
                on.submit(event);
                return !event.defaultPrevented;
            }
            guardCreation(form);
            var seen = [send(true)];
            current.ap.weight = '60';
            gate.arrive('B');
            seen.push(send());
            gate.keep();
            seen.push(send(), send());
            on.pageshow({persisted: true});
            seen.push(send(), send(), delay);
            end();
            seen.push(send());
            return seen;"""))
