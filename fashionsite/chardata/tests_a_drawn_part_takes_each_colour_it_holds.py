# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A part of the drawn character mixes painted pieces and grey ones that take the player's colours."""

import json
import os
import shutil
import subprocess

from django.test import SimpleTestCase
from PIL import Image

from chardata import character_assets

SCRIPT = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'character_preview.js')
PLACE = {'rX': 0.5, 'uX': 0.0, 'tX': 4.0, 'rY': 0.0, 'uY': 0.5, 'tY': -8.0}

DRAW = """
    var painted = [];
    function Pen(own) {
        this.setTransform = function(a, b, c, d, x, y) { this.at = [a, b, c, d, x, y]; };
        this.clearRect = function() {};
        this.getImageData = function() { return {data: Uint8ClampedArray.from([127, 127, 254, 100])}; };
        this.putImageData = function(picture) { this.pixel = Array.from(picture.data); };
        this.drawImage = function(image) {
            if (!own) { painted.push([image.made ? image.pen.pixel : null, this.at[0]]); }
        };
    }
    function board(own) {
        var made = {made: own, pen: new Pen(own), width: 200, height: 200};
        made.getContext = function() { return made.pen; };
        return made;
    }
    global.window = {devicePixelRatio: 2};
    global.document = {createElement: function() { return board(true); }};
    require(%s);
    var preview = new window.CharacterPreview(board(false), {
        assetBase: '/character', look: {body: 1, head: 2, gear: %s}, colors: {1: [10, 20, 30], 3: [40, 50, 60]}});
    preview.manifests = %s;
    preview.image = function() { return {complete: true, naturalWidth: 9, src: 'sheet'}; };
    preview.poses = {orientations: {'1': %s}};
    preview.draw();
    console.log(JSON.stringify(painted));"""


def _skin(parts, symbols=(), emptied=()):
    """`parts` maps a name to colour slots, one square each, and (symbol, covered entries) pairs."""
    skin = character_assets.Skin.__new__(character_assets.Skin)
    skin.textures = [Image.new('RGBA', (4, 4), (90, 90, 90, 255))]
    skin.vertices, skin.triangles, skin.parts = [], [], {}
    skin.symbols, skin.emptied = list(symbols), list(emptied)
    for name, items in parts.items():
        entries, chunks = [], []
        for item in items:
            if isinstance(item, tuple):
                entries.append({'symbolId': item[0], 'entries': item[1], 'transform': PLACE})
                continue
            entries.append({'symbolId': -1, 'entries': 0})
            chunks.append({'startVertexIndex': len(skin.vertices), 'vertexCount': 4, 'textureIndex': 0,
                           'startIndexIndex': len(skin.triangles), 'indexCount': 6})
            left = 5 * (len(chunks) - 1)
            skin.vertices += [{'pos': {'x': left + x, 'y': y, 'z': item}, 'uv': {'x': x / 5, 'y': y / 5}}
                              for x, y in ((0, 0), (5, 0), (5, 5), (0, 5))]
            skin.triangles += [0, 1, 2, 0, 2, 3]
        skin.parts[name] = {'skinChunks': chunks, 'DisplayListEntry': entries}
    return skin


class ADrawnPartTakesEachColourItHolds(SimpleTestCase):

    def _painted(self, manifests, nodes, gear=None):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        pose = {'nodes': nodes, 'places': [[1, 0, 0, 0, 1, 0]],
                'frames': [[value for at in range(len(nodes)) for value in (at, 0)]]}
        done = subprocess.run(
            ['node', '-e', DRAW % tuple(json.dumps(part) for part in (SCRIPT, gear or {}, manifests, pose))],
            capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return json.loads(done.stdout)

    def test_a_part_is_cut_where_its_colour_changes(self):
        images, manifest = character_assets.bake_skin(_skin({'Torse_1': [0, 0, 3, 1, 0]}))
        self.assertEqual([None, 3, 1, None], [layer.get('slot') for layer in manifest['Torse_1']])
        self.assertEqual([0, 10, 15, 20], [layer['x'] for layer in manifest['Torse_1']])
        self.assertEqual((90, 90, 90, 255), images['Torse_1', 1].getpixel((12, 12)))
        self.assertEqual(4, len(images))

    def test_a_node_another_skin_may_draw_keeps_its_place_and_its_own_drawing(self):
        skin = _skin({'Tete_1': [1, (0, 1), 2, 3], 'Chapeau_1': [2], 'ColorGray_1_Nez_1': [1]},
                     symbols=['Chapeau_1', 'ColorGray_1_Nez_1'], emptied=['cheveux_1'])
        skin.parts['Chapeau_1']['DisplayListEntry'].append({'symbolId': 1, 'entries': 0, 'transform': PLACE})
        images, manifest = character_assets.bake_skin(skin)
        self.assertEqual(['Tete_1', 'Chapeau_1', 'cheveux_1'], list(manifest))
        self.assertEqual([1, {'node': 'Chapeau_1', 'm': [0.5, 0, 4.0, 0, 0.5, 8.0]}, 3],
                         [layer.get('slot', layer) for layer in manifest['Tete_1']])
        self.assertEqual([], manifest['cheveux_1'])

    def test_a_part_without_a_drawing_is_kept_as_an_emptied_one(self):
        images, manifest = character_assets.bake_skin(_skin({'Torse_6': [1], 'EpauletteG_6': []}))
        self.assertEqual({('Torse_6', 0)}, set(images))
        self.assertEqual([], manifest['EpauletteG_6'])

    def test_each_layer_is_painted_in_order_with_its_own_colour(self):
        layer = {'x': 0, 'y': 0, 'w': 4, 'h': 4, 'ppu': 1, 'sx': 0, 'sy': 0}
        body = {'Torse_1': [layer, dict(layer, slot=3), dict(layer, slot=1), layer]}
        self.assertEqual([None, [40, 50, 120, 100], [10, 20, 60, 100], None],
                         [row[0] for row in self._painted({'1': body}, [['Torse_1', 0]])])

    def test_a_head_draws_the_hair_it_holds_and_leaves_the_hat_to_its_node(self):
        layer = {'x': 0, 'y': 0, 'w': 4, 'h': 4, 'ppu': 1, 'sx': 0, 'sy': 0}
        hair, tuft, held = dict(layer, slot=1), dict(layer, slot=3), [2, 0, 0, 0, 2, 0]
        head = {'Tete_1': [layer, {'node': 'cheveux_1', 'm': held}, {'node': 'Chapeau_1', 'm': held}],
                'cheveux_1': [hair], 'Chapeau_1': [tuft]}
        nodes, hat = [['Tete_1', 1], ['Chapeau_1', 0]], {'Chapeau_1': layer}
        self.assertEqual([None, [10, 20, 60, 100], [40, 50, 120, 100]],
                         [row[0] for row in self._painted({'1': {}, '2': head}, nodes)])
        self.assertEqual([None, [10, 20, 60, 100], None],
                         [row[0] for row in self._painted({'1': {}, '2': head, '3': hat}, nodes, {'Chapeau': 3})])
        collar = {'Tete_1': [layer], 'Cole_1': [tuft]}
        self.assertEqual([None, [40, 50, 120, 100]],
                         [row[0] for row in self._painted({'1': {}, '2': collar}, [['Tete_1', 0], ['Cole_1', 0]])])
        bald = {'Chapeau_1': layer, 'cheveux_1': []}
        self.assertEqual([None, None],
                         [row[0] for row in self._painted({'1': {}, '2': head, '3': bald}, nodes, {'Chapeau': 3})])
