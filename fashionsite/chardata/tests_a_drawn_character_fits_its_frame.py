# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The drawn character fills its frame, stands on one line and never leaves it, whatever it wears."""

import json
import os
import shutil
import subprocess

from django.test import SimpleTestCase

from chardata.character_look import PREVIEW_SIZES, preview_box
from chardata.modern_sheets import read_source

SCRIPT = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'character_preview.js')
PADDING = 4

DRAW = """
    var painted = [];
    global.window = {devicePixelRatio: 2};
    require(%s);
    var pen = {setTransform: function() { this.at = [].slice.call(arguments); }, clearRect: function() {},
               drawImage: function(image, sx, sy, w, h) { painted.push([this.at, w, h]); }};
    var preview = new window.CharacterPreview({width: 180, height: 210, getContext: function() { return pen; }}, {
        assetBase: '/character', look: %s, scale: 0.78, orientation: '1'});
    var image = {complete: true, naturalWidth: 9};
    preview.manifests = %s;
    preview.mount = %s;
    preview.image = preview.mountImage = function() { return image; };
    preview.poses = {orientations: %s};
    var out = {};
    for (var direction in preview.poses.orientations) {
        painted = [];
        preview.orientation = direction;
        preview.draw();
        out[direction] = {scale: preview.scale, ground: preview.origin[1], painted: painted};
    }
    console.log(JSON.stringify(out));"""


def _layer(left, top, width, height):
    return {'x': left, 'y': top, 'w': width + PADDING, 'h': height + PADDING, 'ppu': 1, 'sx': 0, 'sy': 0}


class ADrawnCharacterFitsItsFrame(SimpleTestCase):

    def _draw(self, body, hat=None, turned=None, mount=None):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        nodes = [['Corps_1', 0], ['Chapeau_1', 0]]
        poses = {direction: {'nodes': nodes, 'places': [place], 'frames': [[0, 0, 1, 0]]}
                 for direction, place in {'1': [1, 0, 0, 0, 1, 0], '2': turned or [1, 0, 0, 0, 1, 0]}.items()}
        skins = {'40': {'Corps_1': [body]}, '7': {'Chapeau_1': [hat] if hat else []}}
        look = {'body': '40', 'gear': {'Chapeau': '7'}}
        if mount:
            look['mount'] = {'bone': 5, 'slot': 1, 'scale': 100}
        done = subprocess.run(
            ['node', '-e', DRAW % tuple(json.dumps(part) for part in (SCRIPT, look, skins, mount, poses))],
            capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return json.loads(done.stdout)

    def _box(self, drawn):
        corners = [(at[0] * x + at[4], at[3] * y + at[5]) for at, width, height in drawn['painted']
                   for x in (PADDING / 2, width - PADDING / 2) for y in (PADDING / 2, height - PADDING / 2)]
        across, down = zip(*corners)
        return min(across), min(down), max(across), max(down)

    def _assert_inside(self, drawn):
        left, top, right, bottom = self._box(drawn)
        self.assertGreaterEqual(round(min(left, top), 3), 0)
        self.assertLessEqual(round(right, 3), 180)
        self.assertLessEqual(round(bottom, 3), 210)

    def test_a_class_is_drawn_at_the_asked_size_on_one_line(self):
        for height in (140, 200):
            with self.subTest(height=height):
                drawn = self._draw(_layer(-40, height, 80, height + 20))['1']
                self.assertEqual((0.78, 184.8), (drawn['scale'], round(drawn['ground'], 3)))
                self._assert_inside(drawn)

    def test_a_tall_hat_makes_the_figure_smaller_instead_of_cutting_it(self):
        drawn = self._draw(_layer(-40, 200, 80, 220), _layer(-30, 300, 60, 120))['1']
        self.assertLess(drawn['scale'], 0.78)
        self._assert_inside(drawn)

    def test_wings_seen_from_one_side_settle_the_size_of_every_direction(self):
        drawn = self._draw(_layer(-40, 200, 80, 220), _layer(-60, 150, 120, 60), turned=[3, 0, 0, 0, 1, 0])
        self.assertLess(drawn['1']['scale'], 0.78)
        self.assertEqual(drawn['1']['scale'], drawn['2']['scale'])
        for direction in '12':
            self._assert_inside(drawn[direction])

    def test_what_lies_under_the_feet_lifts_the_figure(self):
        drawn = self._draw(_layer(-40, 150, 80, 200))['1']
        self.assertLess(drawn['ground'], 184.8)
        self._assert_inside(drawn)

    def test_a_mount_counts_with_its_rider(self):
        row = {'part': '3', 'm': [1, 0, 0, 0, 1, 0]}
        mount = {'parts': {'3': _layer(-150, 120, 300, 140)},
                 'orientations': {'1': [row, {'rider': 1, 'm': [1, 0, 0, 0, 1, 100]}]}}
        drawn = self._draw(_layer(-40, 100, 80, 120), mount=mount)['1']
        self.assertEqual(2, len(drawn['painted']))
        self._assert_inside(drawn)

    def test_the_figure_stands_in_the_middle_of_its_pedestal(self):
        for percent in PREVIEW_SIZES:
            box = preview_box(percent)
            with self.subTest(percent=percent):
                self.assertAlmostEqual(6 / 7, box['css_width'] / box['css_height'], places=3)
                self.assertLessEqual(box['css_width'], 190)
        self.assertIn('html.fm-modern .fm-sol-stage .char-banner-preview{ transform:translateY(12%); }', read_source())
