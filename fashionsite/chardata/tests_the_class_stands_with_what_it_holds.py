# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The drawn character stands with what its class holds: sword, bow, bramble."""

import json
import os
import shutil
import struct
import subprocess
import tempfile
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings
from PIL import Image

from chardata import character_assets, character_look

SCRIPT = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'character_preview.js')
UPRIGHT = (3.0, 0.0, 0.0, 0.0, 3.0, 0.0)

DRAW = """
    var painted = [], shades = [];
    function sheet() {
        return {getContext: function() { return {drawImage: function() {},
            getImageData: function() { return {data: new Uint8ClampedArray([200, 100, 50, 200])}; },
            putImageData: function(picture) { shades.push(Array.from(picture.data)); }}; }};
    }
    global.window = {devicePixelRatio: 2};
    global.document = {createElement: sheet};
    require(%s);
    var pen = {setTransform: function() {}, clearRect: function() {},
               drawImage: function(image) { painted.push([image.src || 'tinted', this.globalAlpha]); }};
    var preview = new window.CharacterPreview({width: 200, height: 200, getContext: function() { return pen; }}, {
        assetBase: '/character', look: {stance: 'stance-8', body: 1, gear: {}}});
    preview.manifests = {'stance-8': {sprite_0: [%s]}, '1': {Torse_1: [%s]}};
    preview.image = function(skin) { return {complete: true, naturalWidth: 9, src: skin}; };
    preview.poses = {orientations: {'1': {nodes: [['Torse_1', 0], ['sprite_0', 0]], places: %s,
                                          frames: [[0, 0, 1, 1, 1, 2]]}}};
    preview.draw();
    console.log(JSON.stringify([painted, shades]));"""


def _record(slot, drawing, node, place, *colours):
    return (struct.pack('<hBx3hxx', slot, 0x31 | 0x04 * bool(colours) | 0x08 * (len(colours) > 1), drawing, node, 0)
            + b''.join(struct.pack('<4b', *colour) for colour in colours) + struct.pack('<6f', *place))


def _bone(animation, *records):
    bone = character_assets.Bone.__new__(character_assets.Bone)
    bone.node_names, bone.drawings = ['Torse_1'], ['sprite_0', 'sprite_1']
    bone.animations = {animation: struct.pack('<4H', 1, len(records), 0, 0) + b'\x00' * 4 + b''.join(records)}
    return bone


class TheClassStandsWithWhatItHolds(SimpleTestCase):

    def test_a_row_names_the_drawing_of_the_bone_and_its_colours(self):
        half, dark = (127, 127, 127, 64), (70, 70, 70, 127)
        bone = _bone('Stand_1', _record(1, -1, 0, UPRIGHT), _record(2, 1, -1, UPRIGHT, half),
                     _record(3, 0, -1, UPRIGHT, dark, (57, 46, 0, 0)), _record(4, -1, -1, UPRIGHT))
        self.assertEqual([[('Torse_1', 0, UPRIGHT), ('sprite_1', 0, UPRIGHT + (64,)),
                           ('sprite_0', 0, UPRIGHT + (127, 70, 70, 70, 57, 46, 0, 0)), (None, 0, UPRIGHT)]],
                         bone.frames('Stand_1'))

    def test_the_preview_paints_it_in_its_row_with_the_colours_of_the_row(self):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        layer = json.dumps({'x': 0, 'y': 0, 'w': 1, 'h': 1, 'ppu': 1, 'sx': 0, 'sy': 0})
        flat = [1, 0, 0, 0, 1, 0]
        done = subprocess.run(['node', '-e', DRAW % (json.dumps(SCRIPT), layer, layer, json.dumps(
            [flat, flat + [63.5], flat + [127, 63.5, 127, 0, 0, 12.7, 0, -63.5]]))],
            capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        painted, shades = json.loads(done.stdout)
        self.assertEqual([[1, 1], ['stance-8', 0.5], ['tinted', 1]], painted)
        self.assertEqual([[100, 126, 0, 72]], shades)

    def test_only_the_drawings_of_the_standing_animation_are_baked(self):
        drawn = _bone('AnimStatiqueExploNewAge8_1', _record(1, 1, -1, UPRIGHT))
        bare = _bone('AnimStatiqueExploNewAge8_1', _record(1, -1, 0, UPRIGHT))
        asked = []

        def bake(_skin, names, _ppu):
            asked.append(names)
            return {('sprite_1', 0): Image.new('RGBA', (4, 4), (9, 9, 9, 255))}, {'sprite_1': [{'w': 4, 'h': 4}]}

        with tempfile.TemporaryDirectory() as folder:
            bundle = os.path.join(folder, 'bones_assets_bone_1-8-static.bundle')
            open(bundle, 'w').close()
            with override_settings(CHARACTER_CACHE_DIR=folder), \
                    mock.patch.object(character_assets, 'bundle_dir', return_value=folder), \
                    mock.patch.object(character_assets, 'Skin'), \
                    mock.patch.object(character_assets, 'bake_skin', side_effect=bake), \
                    mock.patch.object(character_assets, 'Bone', side_effect=[bare, drawn]):
                self.assertIsNone(character_assets.ensure_skin('stance-8'))
                self.assertFalse(character_assets.has_skin('stance-8'))
                self.assertEqual({'sprite_1': [{'w': 4, 'h': 4, 'sx': 0, 'sy': 0}]}, character_assets.ensure_skin('stance-8'))
                self.assertTrue(character_assets.has_skin('stance-8'))
        self.assertEqual([['sprite_1']], asked)

    def test_the_look_asks_for_it_only_on_foot(self):
        char = SimpleNamespace(char_class='Iop', gender=0, colors='', hidden_parts='')
        pet = SimpleNamespace(slot='pet', id=1, item_added=True)
        with mock.patch.object(character_look, 'preview_is_on', return_value=True), \
                mock.patch.object(character_look, 'has_bone', return_value=True), \
                mock.patch.object(character_look, 'mount_look', return_value={'bone': '9'}), \
                mock.patch.object(character_look, 'has_skin', return_value=True):
            on_foot = character_look.get_character_look(char, SimpleNamespace(item_list=[]))
            riding = character_look.get_character_look(char, SimpleNamespace(item_list=[pet]))
        with mock.patch.object(character_look, 'preview_is_on', return_value=True), \
                mock.patch.object(character_look, 'has_skin', return_value=False):
            unbaked = character_look.get_character_look(char, SimpleNamespace(item_list=[]))
        self.assertEqual(['stance-8', None, None], [look['stance'] for look in (on_foot, riding, unbaked)])
        self.assertIn('/character/parts/stance-8/', ' '.join(
            link['url'] for link in character_assets.preload_links(on_foot)))
