import json

from django.template import Context, Template
from django.test import TestCase

from chardata import tests_a_character_that_cannot_be_drawn_leaves_the_class_picture as preview
from chardata.character_look import preview_box


PAGE = """
var apiBase = '', requests = [], drawings = [], failures = 0, ids = {};
var window = global;
function control(slot) {
    return {dataset: {slot: String(slot)}, style: {}, checked: true, title: 'Colour ' + slot,
        addEventListener: function(name, fn) { this[name] = fn; },
        cloneNode: function() { return control(1); },
        remove: function() { inputs.splice(inputs.indexOf(this), 1); }};
}
var inputs = [1, 2, 3, 4, 5].map(control), boxes = [control('hat'), control('cloak')];
function get(name) { return ids[name] || (ids[name] = {...control(0), id: name}); }
var document = {getElementById: get, querySelectorAll: function() { return boxes; }};
var gender = get('character-gender'), colors = get('character-colors');
gender.dataset.gender = '0';
colors.querySelectorAll = function() { return inputs.slice(); };
colors.insertBefore = function(input) { inputs.push(input); };
var CharacterPreview = {show: function(canvas, options) { drawings.push(options.look); }};
function sayNotSaved() { failures++; }
var $ = {post: function(path, data, ok) {
    var call = {path: path, data: data, ok: ok};
    requests.push(call);
    return {fail: function(fn) { call.fail = fn; }};
}};
function edit(index, value) {
    inputs[index].value = '#' + value;
    colors.change({target: inputs[index]});
}
function accept(next) { requests.shift().ok(next); }
function check(value) { if (!value) { throw new Error('unexpected state'); } }
%s
var original = drawings[0];
%s
console.log('done');
"""


class AppearanceQueueTests(TestCase):
    _node = preview.ACharacterThatCannotBeDrawnLeavesTheClassPicture._node

    def _run(self, steps):
        with open(preview.PAGE, encoding='utf-8') as page:
            script = page.read().split("chardata/character_preview.js", 1)[1]
        script = script.split('<script>', 1)[1].split('</script>', 1)[0]
        look = {'body': 1, 'head': 2, 'gender': 0, 'hidden': [], 'family': 'dofus2',
                'colors': {i: [1, 2, 3] for i in range(1, 6)}}
        source = Template('{% load l10n %}' + script).render(Context({
            'character_look': json.dumps(look), 'preview_boxes': '{}', 'preview_box': preview_box(100),
            'char': {'id': 42}, 'is_guest': False, 'is_generation_snapshot': False}))
        self.assertEqual('done', self._node(PAGE % (source, steps)))

    def test_a_failed_hide_does_not_reverse_the_later_clicks(self):
        self._run("""
            boxes[0].checked = false;
            boxes[0].change();
            boxes[0].checked = true;
            boxes[0].change();
            boxes[1].checked = false;
            boxes[1].change();
            check(requests.length === 1 && requests[0].data.hidden === 'hat');
            requests.shift().fail({});
            check(requests.length === 1 && requests[0].data.hidden === 'cloak');
            accept({...original, hidden: ['cloak']});
            check(boxes[0].checked && !boxes[1].checked && drawings.at(-1).hidden[0] === 'cloak');
            boxes[0].checked = false;
            boxes[0].change();
            requests.shift().fail({});
            check(boxes[0].checked && !boxes[1].checked && failures === 1);
        """)

    def test_new_defaults_and_the_last_edit_of_each_slot_survive_a_family_change(self):
        self._run("""
            gender.click();
            edit(0, '111111');
            edit(0, '777777');
            edit(2, '121212');
            check(requests.length === 1 && requests[0].data.gender === '1');
            var next = {...original, family: null, gender: 1, colors: {}};
            for (var i = 1; i <= 6; i++) { next.colors[i] = [4, 5, 6]; }
            accept(next);
            check(drawings.length === 1 && requests.length === 1);
            check(requests[0].data.colors === '777777,040506,121212,040506,040506,040506');
            next.colors[1] = [119, 119, 119];
            next.colors[3] = [18, 18, 18];
            accept(next);
            check(inputs.length === 6 && inputs[5].value === '#040506');
            check(inputs[0].value === '#777777' && drawings.at(-1) === next);
            get('character-colors-reset').click();
            check(requests[0].data.colors === '');
            accept(original);
            check(inputs.length === 5 && inputs[0].value === '#010203');
        """)

    def test_showing_and_hiding_a_mount_changes_the_number_of_swatches(self):
        self._run("""
            boxes[0].dataset.slot = 'mount';
            boxes[0].checked = true;
            boxes[0].change();
            var colors6 = {...original.colors, 6: [4, 5, 6]};
            accept({...original, family: null, mount: {bone: 7}, colors: colors6});
            check(inputs.length === 6 && inputs[5].value === '#040506');
            boxes[0].checked = false;
            boxes[0].change();
            check(requests[0].data.hidden === 'mount');
            accept({...original, hidden: ['mount']});
            check(inputs.length === 5 && !boxes[0].checked);
        """)

    def test_a_failed_colour_save_keeps_later_choices_and_a_reset_discards_old_edits(self):
        self._run("""
            edit(1, 'abcdef');
            edit(0, 'fedcba');
            requests.shift().fail({});
            check(requests[0].data.colors === 'fedcba,abcdef,010203,010203,010203');
            edit(0, '777777');
            get('character-colors-reset').click();
            edit(1, '123456');
            accept(original);
            check(requests[0].data.colors === '');
            accept(original);
            check(requests[0].data.colors === '010203,123456,010203,010203,010203');
            requests.shift().fail({});
            check(inputs[1].value === '#010203' && drawings.at(-1) === original);
        """)
