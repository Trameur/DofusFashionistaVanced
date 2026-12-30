# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""After a save whose answer never came, the next save posts again every value the lost one sent."""
import re

from django.test import SimpleTestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script

PAGE = r"""
var KEYS = ['str', 'int', 'agi', 'hp'];
var detailTracker = null, savesStateEngine = [], timers = [], loads = [], posted = [], handlers = {}, records = 0;
var question = {hidden: true}, resetBox = {value: '0'}, page = {}, saved = null;
var nothing = new Proxy(function() {}, {
    get: function(target, name) {
        return name === 'length' ? 0 : name === Symbol.toPrimitive ? function() { return ''; } : nothing;
    },
    apply: function() { return nothing; }
});
function copy(value) { return JSON.parse(JSON.stringify(value)); }
function preset(boxes) {
    var weights = {str: 1, int: 1, agi: 1, hp: 1};
    boxes.forEach(function(key) { weights[key] = 40 - 10 * (boxes.length - 1); });
    return {weights: weights, minimums: {str: '', int: '', agi: '', hp: 1000 + 100 * boxes.length}};
}
function stateOf(boxes, changed, snapshot) {
    var state = preset(boxes);
    Object.assign(state.weights, changed);
    return Object.assign(state, {boxes: boxes, defaults: preset(boxes).weights, maximums: [], followed: ['hp'],
                                 weight_snapshot: snapshot});
}
function row(key) {
    return {
        attr: function() { return key; },
        hasClass: function() { return false; },
        find: function(selector) {
            return selector === '.wm-min-input'
                ? {val: function(value) { page.minimums[key] = String(value); }} : nothing;
        }
    };
}
function listen(owner) {
    return function(event, selector, run) {
        var name = owner + (run ? ' ' + selector : '');
        (handlers[name] = handlers[name] || []).push(run || selector);
    };
}
function happen(name, target) {
    (handlers[name] || []).forEach(function(run) { run.call(target); });
}
var elements = {
    '#setup-preview': {is: function() { return true; },
                       attr: function(name) {
                           return name === 'data-preview-url' ? '/preview'
                               : String(setupSameValues(saved.weights, preset(saved.boxes).weights) || '');
                       }},
    '#main_form': {length: 1, on: listen('form'), find: function(selector) {
        if (selector === 'input.setup-weights-field') {
            return {remove: function() { posted = []; }};
        }
        return {each: function(run) {
            KEYS.slice(0, 3).forEach(function(key) {
                run.call({name: 'check_' + key, checked: page.boxes.indexOf(key) >= 0});
            });
        }, val: function() { return page.priority; }};
    }},
    '#setup-preview-block': {on: listen('block'), find: function(selector) {
        var rows = {not: function() { return rows; }, each: function(run) {
            KEYS.forEach(function(key) { run.call({row: key}); });
        }};
        return selector === '.wm-row' ? rows : nothing;
    }},
    '#setup-preview-keep': {on: listen('keep'), prop: function(name, value) { question.hidden = value; }},
    '#button-save': {trigger: function() { page.save(); }}
};
function setupSameValues(one, other) {
    return KEYS.every(function(key) { return Number(one[key]) === Number(other[key]); });
}
$ = function(target) {
    if (target === resetBox) {
        return {val: function() { return resetBox.value; }};
    }
    if (target && target.row) {
        return row(target.row);
    }
    if (target && target.closest) {
        return {closest: function() { return {attr: function() { return target.closest; }}; }};
    }
    if (typeof target === 'string' && target.indexOf('<input') === 0) {
        return {attr: function(field) {
            return {appendTo: function() { posted.push([field.name, String(field.value)]); }};
        }};
    }
    return elements[target] || nothing;
};
$.extend = Object.assign;
$.trim = function(text) { return String(text).trim(); };
$.each = function(list, run) { list.forEach(function(entry, i) { run.call(entry, i, entry); }); };
document.getElementById = function(id) {
    return id === 'weights_reset' ? resetBox : {textContent: JSON.stringify(id === 'wm-state' ? saved : saved.defaults)};
};
document.addEventListener = function(event, run) {
    run({target: {closest: function() { return {id: 'button-save'}; }}});
};
document.documentElement = {classList: {contains: function() { return false; }}};
window.setTimeout = function(run, wait) {
    timers.push({run: run, wait: wait});
    return timers[timers.length - 1];
};
window.clearTimeout = function(timer) {
    timers = timers.filter(function(kept) { return kept !== timer; });
};
window.fetch = function(url) {
    return new Promise(function(done, fail) {
        var boxes = KEYS.filter(function(key) { return url.indexOf('check_' + key + '=') >= 0; });
        loads.push({fail: fail, done: function() {
            done({ok: true, json: function() { return Promise.resolve(preset(boxes)); }});
        }});
    });
};
window.setupDraft = {record: function() { records += 1; }};
function wmBlockSummary() { return ''; }
function wmInit() {
    return {applyState: function(state) {
        KEYS.forEach(function(key) {
            page.weights[key] = String(state.weights[key]);
            page.minimums[key] = String(state.minimums[key]);
        });
        resetBox.value = '0';
    }, refresh: nothing, caps: nothing, base: nothing, defaults: nothing};
}
setupBlockRows = function() {
    var rows = {};
    KEYS.forEach(function(key) {
        rows[key] = {weight: page.weights[key], min: page.minimums[key], aggregate: false};
    });
    return rows;
};
setupBlockMaximums = function() { return []; };
setupDetailCriteria = function() {
    return {className: 'Iop', level: '200', boxes: page.boxes.slice(), priority: page.priority,
            playMode: 'general', temporix: null};
};
page.open = function(state) {
    saved = state;
    page.boxes = state.boxes.slice();
    page.priority = 'balanced';
    page.weights = {};
    page.minimums = {};
    wmInit().applyState(state);
    editPage();
    detailTracker = window.detailTracker = setupDetailTracker(function() {
        return setupDetailGroups(setupDetailCriteria());
    });
    window.setupWeightsRestore(state, false, []);
};
page.type = function(key, value) {
    page.weights[key] = String(value);
    happen('block .wm-input');
};
page.tick = function(key) {
    page.boxes = KEYS.filter(function(box) { return (page.boxes.indexOf(box) >= 0) !== (box === key); });
    happen('form');
};
page.wait = async function(refused) {
    for (var i = 0; i < 6; i++) {
        var due = timers.filter(function(timer) { return !(timer.wait >= 20000); });
        timers = [];
        due.forEach(function(timer) { timer.run(); });
        await flush();
        loads.splice(0).forEach(function(load) { return refused ? load.fail(new Error('lost')) : load.done(); });
        await flush();
    }
};
page.asked = function() { return !question.hidden; };
page.keep = function() { happen('keep #setup-preview-keep-yes'); };
page.recompute = function() { happen('keep #setup-preview-keep-no'); };
page.sent = [];
page.save = function() {
    if (!window.setupWeightsSending()) {
        return null;
    }
    detailTracker.sending();
    page.sent.push(Object.fromEntries(posted));
    return page.sent[page.sent.length - 1];
};
page.answered = function(state) {
    saved = state;
    window.setupWeightsRestore(state, true, detailTracker.restore(function(kept) {
        if (kept.indexOf('aspects') < 0) {
            page.boxes = state.boxes.slice();
        }
    }));
};
"""


def run_page(case, steps):
    source = _read('static', 'chardata', 'setup.js').replace('\r\n', '\n')
    blocks = re.findall(r'^\$\(document\)\.ready\(function\(\) \{\n(.*?)^\}\);', source, re.S | re.M)
    edit = [block for block in blocks if "!$panel.is('[data-edit]')" in block]
    case.assertEqual(1, len(edit))
    return run_script(case, '\n'.join([PAGE, 'function editPage() {', edit[0], '}', steps]))


class SaveWithoutAnAnswerTests(SimpleTestCase):

    def test_a_value_put_back_after_a_lost_answer_is_posted(self):
        sent = run_page(self, """
            page.open(stateOf(['str'], {}, 'first'));
            page.type('str', 250);
            page.save();
            page.type('str', 40);
            return page.save();
        """)
        self.assertEqual('40', sent.get('weight_str'))

    def test_a_value_put_back_after_two_lost_answers_is_posted(self):
        sent = run_page(self, """
            page.open(stateOf(['str'], {}, 'first'));
            page.type('str', 250);
            page.save();
            page.type('str', 40);
            page.type('int', 9);
            page.save();
            page.type('int', 1);
            page.save();
            return page.save();
        """)
        self.assertEqual({'weight_str': '40', 'weight_int': '1'},
                         {name: value for name, value in sent.items() if name.startswith('weight_')})

    def test_an_answered_save_leaves_nothing_to_post_again(self):
        sent = run_page(self, """
            page.open(stateOf(['str'], {}, 'first'));
            page.type('str', 250);
            page.save();
            page.answered(stateOf(['str'], {str: 250}, 'second'));
            page.type('int', 9);
            return page.save();
        """)
        self.assertEqual({'weight_int': '9'},
                         {name: value for name, value in sent.items() if name.startswith('weight_')})
