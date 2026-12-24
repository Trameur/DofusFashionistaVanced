# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Hair, hats and wings of the drawn character follow the order of the game client."""

import importlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase
from PIL import Image

from chardata import character_assets, character_look

SCRIPT = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'character_preview.js')
UPRIGHT = (3.0, 0.0, 0.0, 0.0, 3.0, 0.0)

DRAW = """
    var painted = [];
    global.window = {devicePixelRatio: 2};
    require(%s);
    var pen = {setTransform: function(a) { this.size = a; }, clearRect: function() {},
               drawImage: function(image) { painted.push([image.src, this.size]); }};
    var preview = new window.CharacterPreview({width: 200, height: 200, getContext: function() { return pen; }}, {
        assetBase: '/character', look: {body: 1, head: 2, gear: {Chapeau: 3}, covered: %s}});
    preview.manifests = %s;
    preview.image = function(skin) { return {complete: true, naturalWidth: 9, src: skin}; };
    preview.poses = {orientations: {'1': %s}};
    preview.draw();
    console.log(JSON.stringify(painted));"""


def _tool(name):
    folder = os.path.join(os.path.dirname(settings.BASE_DIR), 'itemscraper')
    with mock.patch.object(sys, 'path', [folder] + sys.path):
        return importlib.import_module(name)


def _record(slot, node=None, covers=0, place=None, colour=False):
    flag = 0x20 * (node is not None) + 0x04 * colour + 0x10 * (place is not None)
    return (struct.pack('<hBx', slot, flag)
            + (struct.pack('<3hxx', -1, node, covers) if node is not None else b'')
            + b'\x61\x61\x61\x7f' * colour + (struct.pack('<6f', *place) if place else b''))


def _bone(names, *frames):
    bone = character_assets.Bone.__new__(character_assets.Bone)
    bone.node_names = list(names)
    bone.animations = {'Stand_1': struct.pack('<4H', len(frames), len(frames[0]), 0, 0)
                       + b'\x00' * 4 * len(frames) + b''.join(b''.join(frame) for frame in frames)}
    return bone


class AWornPieceTakesThePlaceTheClientGivesIt(SimpleTestCase):

    def _painted(self, manifests, nodes, covered=()):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        pose = {'nodes': nodes, 'places': [[1, 0, 0, 0, 1, 0]],
                'frames': [[value for at in range(len(nodes)) for value in (at, 0)]]}
        done = subprocess.run(
            ['node', '-e', DRAW % tuple(json.dumps(part) for part in (SCRIPT, list(covered), manifests, pose))],
            capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return json.loads(done.stdout)

    def test_a_frame_keeps_what_the_one_before_it_said(self):
        moved, dimmed = UPRIGHT[:5] + (7.0,), UPRIGHT + (127, 97, 97, 97, 0, 0, 0, 0)
        bone = _bone(['Tete_1', 'Chapeau_1'],
                     [_record(4, 0, 1, UPRIGHT, colour=True), _record(2, 1, 0, UPRIGHT)],
                     [_record(2, place=moved), _record(4)])
        self.assertEqual([[('Tete_1', 1, dimmed), ('Chapeau_1', 0, UPRIGHT)],
                          [('Chapeau_1', 0, moved), ('Tete_1', 1, dimmed)]], bone.frames('Stand_1'))

    def test_a_node_counts_only_the_rows_the_preview_receives_under_it(self):
        pose = character_assets.pose_of([[('Tete_1', 3, UPRIGHT), (None, 0, UPRIGHT), ('carried_1_0', 0, UPRIGHT),
                                          ('Natte_1', 0, UPRIGHT), ('Cape_1', 0, UPRIGHT)]])
        self.assertEqual([('Tete_1', 1), ('Natte_1', 0), ('Cape_1', 0)], pose['nodes'])
        self.assertEqual(([UPRIGHT], [[0, 0, 1, 0, 2, 0]]), (pose['places'], pose['frames']))

    def test_a_drawn_node_takes_the_place_of_the_rows_under_it(self):
        layer = {'x': 0, 'y': 0, 'w': 4, 'h': 4, 'ppu': 1, 'sx': 0, 'sy': 0}
        body, nodes = {'Ombre_1': [layer]}, [['Ombre', 1], ['Ombre_1', 0]]
        self.assertEqual([1], [row[0] for row in self._painted({'1': body}, nodes)])
        self.assertEqual([2], [row[0] for row in self._painted({'1': body, '2': {'Ombre': [layer]}}, nodes)])

    def test_a_hat_a_head_holds_is_drawn_once_at_the_size_of_its_node(self):
        layer = {'x': 0, 'y': 0, 'w': 4, 'h': 4, 'ppu': 1, 'sx': 0, 'sy': 0}
        head = {'Tete_1': [layer, {'node': 'Chapeau_1', 'm': [1.5, 0, 0, 0, 1.5, 0]}]}
        self.assertEqual([[2, 1], [3, 1.5]],
                         self._painted({'1': {}, '2': head, '3': {'Chapeau_1': [layer]}},
                                       [['Tete_1', 1], ['Chapeau_1', 0]]))

    def test_an_ear_leans_the_way_its_head_gives_it(self):
        skin = character_assets.Skin.__new__(character_assets.Skin)
        skin.symbols = ['Oreille_5']
        skin.parts = {'Tete_5': {'skinChunks': [], 'DisplayListEntry': [{'symbolId': 0, 'entries': 0, 'transform': {
            'rX': 0.9, 'uX': 0.25, 'tX': 1.5, 'rY': 0.0, 'uY': 0.9, 'tY': -5.0}}]}}
        self.assertEqual([('Oreille_5', [0.9, 0, 1.5, -0.25, 0.9, 5.0])], skin.paint_list('Tete_5'))

    def test_hair_takes_the_size_its_head_gives_it(self):
        layer = {'x': 0, 'y': 0, 'w': 4, 'h': 4, 'ppu': 1, 'sx': 0, 'sy': 0}
        head = {'Tete_1': [layer, {'node': 'cheveux_1', 'm': [0.9, 0, 0, 0, 0.9, 0]}], 'cheveux_1': [layer]}
        self.assertEqual([[2, 1], [2, 0.9]], self._painted({'1': {}, '2': head}, [['Tete_1', 0]]))

    def test_hair_the_hat_covers_is_not_drawn(self):
        layer = {'x': 0, 'y': 0, 'w': 4, 'h': 4, 'ppu': 1, 'sx': 0, 'sy': 0}
        head = {'Tete_1': [layer, {'node': 'cheveux_1', 'm': [1, 0, 0, 0, 1, 0]}], 'cheveux_1': [layer],
                'Natte_1': [layer]}
        nodes = [['Natte_1', 0], ['Tete_1', 0]]
        self.assertEqual(3, len(self._painted({'1': {}, '2': head}, nodes)))
        self.assertEqual(1, len(self._painted({'1': {}, '2': head}, nodes, ['Natte_1', 'cheveux_1'])))

    def test_the_covers_are_those_of_the_class_wearing_the_piece(self):
        covers = {'covers': [{'cheveux_': '01', 'Natte_': '1'}, {'Barbe_': '5'}], 'skins': {'7': {'': 0, '3-1': 1}}}
        with mock.patch.object(character_look, '_covers', covers):
            self.assertEqual(['Natte_1', 'cheveux_0', 'cheveux_1'], character_look.covered_nodes([7, 8], 3, 0))
            self.assertEqual(['Barbe_5'], character_look.covered_nodes([7], 3, 1))
            self.assertEqual(['cheveux_0', 'cheveux_1'], character_look.covered_nodes(['dofus2-7'], 3, 0))

    def test_the_closest_rule_of_the_client_wins(self):
        def rule(kind, info, slot, mask):
            return {'slotRuleType': kind, 'slotRuleInfo': info, 'slotsRules': [{'id': slot, 'mask': mask}]}
        tool = _tool('store_gear_covers')
        lists = [rule(0, 9, 5, 0), rule(1, 3, 16, 0b000111), rule(2, 7, 2, 0), rule(3, 40, 13, 0)]
        self.assertEqual([{'cheveux_': '01256'}, {'Natte_': '256'}, {'Barbe_': '01256'}, {'NatteHaute_': '01256'}],
                         [tool.hidden_families(lists, *look) for look in ((1, 0, 0), (3, 0, 0), (3, 1, 0), (3, 1, 40))])

    def test_a_piece_that_names_a_node_without_drawing_it_empties_it(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, colour in (('1_Chapeau_1', 255), ('2_Natte_1', 0)):
                os.makedirs(os.path.join(folder, 'DefineSprite_' + name))
                Image.new('RGBA', (4, 4), (9, 9, 9, colour)).save(
                    os.path.join(folder, 'DefineSprite_' + name, '1.png'))
            self.assertEqual(['Masque_1', 'NatteB_1', 'Natte_1', 'Natte_Basse_1'], _tool('bake_dofus2_skins').emptied_by(
                ['Chapeau_1', 'Natte_1', 'Masque_1', 'Symbole_1'], folder))
            square = Image.new('RGBA', (4, 4), (9, 9, 9, 255)), {'x': 0, 'y': 0, 'w': 4, 'h': 4, 'ppu': 4}
            _tool('bake_touch_skins').write_skin({'Chapeau_1': square}, Path(folder) / 'made', ['Natte_1'])
            manifest = json.loads((Path(folder) / 'made' / ('parts-v%d.json' % character_assets.SKIN_FORMAT)).read_text())
        self.assertEqual([], manifest['Natte_1'])
        self.assertIn('Chapeau_1', manifest)
