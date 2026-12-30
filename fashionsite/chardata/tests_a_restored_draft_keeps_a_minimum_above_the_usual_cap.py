# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A restored draft that turns TemporiX on keeps a minimum above the cap the page opened with."""
import re

from django.test import SimpleTestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script

PAGE = """
    var env;
    var nothing = new Proxy(function() {}, {
        get: function(target, name) {
            return name === 'length' ? 1 : name === Symbol.toPrimitive ? function() { return ''; } : nothing;
        },
        apply: function() { return nothing; }
    });
    var ap = {id: 'min_ap', type: 'number', value: '10', max: '12'};
    var mode = {name: 'temporix', type: 'checkbox', value: 'on', checked: false};
    function clamp() {
        ap.value = ap.max !== undefined && Number(ap.value) > Number(ap.max) ? ap.max : ap.value;
    }
    $ = Object.assign(function(target) {
        if (target === '.wm-min-input') {
            return {removeAttr: function(name) { delete ap[name]; }};
        }
        if (target === ap || target === mode) {
            return {closest: function() { return []; },
                    trigger: function() { clamp(); return {trigger: clamp}; }};
        }
        return nothing;
    }, {each: function(list, run) {
        if (Array.isArray(list)) {
            list.forEach(function(entry, i) { run(i, entry); });
        }
    }});
    document.getElementById = function(id) { return id === 'main_form' ? {elements: [mode, ap]} : null; };
    window.location = {hash: ''};
    window.setTimeout = function() {};
    setupOpenSession = function() { return null; };
    setupDraftSession = function(given) { env = given; return {}; };
    (function() {PAGE_BLOCK})();
    var fits = FITS;
    env.restore(fits, {fields: fits});
    return ap.value;
"""


class RestoredCapTests(SimpleTestCase):

    def restored(self, fits):
        source = _read('static', 'chardata', 'setup.js').replace('\r\n', '\n')
        blocks = re.findall(r"^\$\(document\)\.ready\(function\(\) \{\n(    var \$jumps = .*?)^\}\);", source, re.S | re.M)
        self.assertEqual(1, len(blocks))
        return run_script(self, PAGE.replace('PAGE_BLOCK', blocks[0]).replace('FITS', fits))

    def test_the_minimum_comes_back_as_typed_when_the_draft_turns_temporix_on(self):
        self.assertEqual('14', self.restored("[['min_ap', '10', '14'], ['temporix=on', '0', '1']]"))

    def test_the_cap_still_holds_when_the_draft_does_not_touch_temporix(self):
        self.assertEqual('12', self.restored("[['min_ap', '10', '14']]"))
