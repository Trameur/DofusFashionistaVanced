# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""When the art of a character is missing, the build page shows the picture of the class in its place."""
import json
import os
import shutil
import subprocess

from django.test import SimpleTestCase

HERE = os.path.dirname(__file__)
SCRIPT = os.path.join(HERE, 'static', 'chardata', 'character_preview.js')
PAGE = os.path.join(HERE, 'templates', 'chardata', 'solution.html')

LOAD = """
    global.window = {devicePixelRatio: 1};
    var missing = %s;
    global.fetch = function(url) {
        var pose = {nodes: [['Body', 0]], places: [[1, 0, 0, 0, 1, 0]], frames: [[0, 0]]};
        var data = url.indexOf('/poses/') > 0 ? {orientations: {'1': pose}} : {Body: [{sx: 0, sy: 0, w: 9, h: 9}]};
        return Promise.resolve({ok: true, json: function() { return data; }});
    };
    global.Image = function() {
        var image = this;
        image.complete = false;
        image.naturalWidth = 0;
        image.decode = function() {
            image.complete = true;
            if (image.src.indexOf('/parts/' + missing + '/') > 0) { return Promise.reject(new Error('404')); }
            image.naturalWidth = 9;
            image.naturalHeight = 9;
            return Promise.resolve();
        };
    };
    require(%s);
    var preview = new window.CharacterPreview({width: 180, height: 210, getContext: function() { return {}; }}, {
        assetBase: '/character', look: {bones: '1-8-static', body: '40', head: '41', gear: {}}, scale: 1});
    preview.load().then(function() { console.log('drawn'); }, function(error) { console.log(error.message); });"""


class ACharacterThatCannotBeDrawnLeavesTheClassPicture(SimpleTestCase):

    def _node(self, script):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        done = subprocess.run(['node', '-e', script], capture_output=True, text=True,
                              encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return done.stdout.strip()

    def _load(self, missing):
        return self._node(LOAD % (json.dumps(missing), json.dumps(SCRIPT)))

    def test_a_character_with_all_its_art_is_drawn(self):
        self.assertEqual('drawn', self._load('none'))

    def test_a_body_without_its_sheet_is_not_drawn_as_an_empty_frame(self):
        self.assertEqual('no character art', self._load('40'))

    def test_the_picture_takes_the_place_of_the_canvas(self):
        with open(PAGE, encoding='utf-8') as handle:
            box = handle.read().split('<div class="char-banner-preview-box"', 1)[1].split('</div>', 1)[0]
        self.assertRegex(box, r'<img [^>]*char-banner-avatar')
        self.assertRegex(box, r'<canvas [^>]*visibility:hidden')
        self.assertNotIn('display:none', box)
