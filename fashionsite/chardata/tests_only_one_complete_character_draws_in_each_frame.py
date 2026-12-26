import json

from django.test import TestCase

from chardata import tests_a_character_that_cannot_be_drawn_leaves_the_class_picture as preview


SCENE = """
global.window = global;
require(%s);
var tasks = new Set(), events = {}, painted = [], missing = '', delayed = [];
var requested = [];
var m = [1, 0, 0, 0, 1, 0], layer = {x: 0, y: 1, w: 6, h: 6, ppu: 1, sx: 0, sy: 0};
var pose = {nodes: [['Body', 0], ['Head', 0], ['Hair', 0], ['Hat', 0]],
            places: [m], frames: [[0, 0, 1, 0, 2, 0, 3, 0]]};
global.requestAnimationFrame = function(fn) { tasks.add(fn); return fn; };
global.cancelAnimationFrame = function(fn) { tasks.delete(fn); };
global.Image = function() {
    this.complete = true;
    this.naturalWidth = this.naturalHeight = 6;
    this.decode = async function() {
        requested.push(this.src);
        if (missing === 'small' && this.src.includes('7.png')) { this.naturalWidth = 5; }
        if (missing && this.src.includes(missing)) { throw new Error('broken'); }
    };
};
global.fetch = async function(url) {
    requested.push(url);
    var data;
    if (url.includes('/poses/')) {
        if (url.includes('delay')) { await new Promise(done => delayed.push(done)); }
        data = {frameRate: 15, orientations: missing === 'empty' ? {} : {1: pose, 2: pose}};
    } else if (url.includes('/mount/')) {
        var rows = [{part: 7, m: m}, {rider: 'seat', m: m}];
        data = {parts: missing === 'unlisted' ? {} : {7: layer},
                orientations: {1: rows, 2: missing === 'seat' ? [rows[0]] : rows}};
    } else if (url.includes('/parts/2/')) {
        data = {Head: [layer], Hair: [missing === 'bottom' ? {...layer, sy: 1} : layer]};
    } else if (url.includes('/parts/3/')) {
        data = {Hat: [missing === 'left' ? {...layer, sx: -1} : layer]};
    } else {
        data = {Body: [missing === 'right' ? {...layer, sx: 1} : layer]};
    }
    return {ok: !(missing && url.includes(missing)), json: async () => data};
};
var picture = {style: {}};
var pen = {setTransform: function() {}, clearRect: function() { painted = []; },
           drawImage: function(img) { painted.push(img.src); }};
var canvas = {width: 180, height: 210, style: {}, previousElementSibling: picture,
    getContext: () => pen,
    addEventListener: function(name, fn) { (events[name] ||= new Set()).add(fn); },
    removeEventListener: function(name, fn) { events[name].delete(fn); }};
function show(extra, options) {
    var look = {bones: 'stand', body: 1, head: 2, gear: {Hat: 3}, covered: ['Hair'],
                covers: {3: ['Hair']}, files: {1: 'sheet', 'mount-5': 'abc'}, ...extra};
    return CharacterPreview.show(canvas, {look: look, assetBase: '/character', ...options});
}
function check(value) { if (!value) { throw new Error('unexpected state'); } }
(async function() {
    %s
    console.log('done');
}());
"""


class CompletePreviewTests(TestCase):
    _node = preview.ACharacterThatCannotBeDrawnLeavesTheClassPicture._node

    def _run(self, steps):
        self.assertEqual('done', self._node(SCENE % (json.dumps(preview.SCRIPT), steps)))

    def test_only_the_latest_load_starts_and_turning_survives_twenty_rebuilds(self):
        self._run("""
            var first = show({bones: 'delay1'}), second = show({bones: 'delay2'});
            check(picture.style.visibility === 'visible');
            await show({body: 4});
            canvas.preview.turn(1);
            delayed.forEach(done => done());
            await Promise.all([first, second]);
            for (var i = 0; i < 20; i++) {
                await show({body: 4});
                canvas.preview.start();
                check(canvas.preview.orientation === '2');
                check(tasks.size === 1 && painted[0].includes('/parts/4/'));
                check(Object.keys(events).length === 4);
                check(Object.values(events).every(list => list.size === 1));
            }
            canvas.preview.stop();
            check(!tasks.size && Object.values(events).every(list => !list.size));
        """)

    def test_a_missing_head_or_pose_restores_the_avatar_and_a_retry_shows_the_canvas(self):
        self._run("""
            for (missing of ['1/atlas', '2/atlas', '2/parts', '/poses/', 'empty']) {
                await show();
                check(picture.style.visibility === 'visible' && !tasks.size);
                missing = '';
                await show();
                check(canvas.style.visibility === 'visible' && tasks.size === 1);
            }
        """)

    def test_mixed_art_never_reaches_the_canvas(self):
        self._run("""
            var ride = {bones: 'riding', standing: {bones: 'stand'}, mount: {bone: 5, slot: 'seat'}};
            for (missing of ['bottom', 'right', 'left', 'unlisted', 'small']) {
                await show(ride);
                check(picture.style.visibility === 'visible' && !tasks.size && !painted.length);
            }
        """)

    def test_an_unavailable_hat_leaves_the_hair_and_a_missing_mount_leaves_a_standing_body(self):
        self._run("""
            for (missing of ['3/atlas', '3/parts']) {
                await show();
                check(painted.length === 3 && painted[2].includes('/parts/2/'));
                check(painted[0].endsWith('atlas.webp?art=sheet'));
            }
            var ride = {bones: 'riding', standing: {bones: 'stand'}, mount: {bone: 5, slot: 'seat'}};
            for (missing of ['7.png', 'seat', '/mount/5/parts', '/poses/riding']) {
                await show(ride);
                check(!canvas.preview.mount && painted.length === 3 && tasks.size === 1);
                check(canvas.style.visibility === 'visible');
            }
            missing = '';
            await show(ride);
            check(painted[0].endsWith('7.png?art=abc') && painted.length === 4);
        """)
