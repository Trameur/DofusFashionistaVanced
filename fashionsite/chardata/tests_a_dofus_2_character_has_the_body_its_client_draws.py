# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Dofus 2 and Dofus Touch characters stand in the body and the colours their own client draws."""

import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from PIL import Image

from chardata import character_look

SCRIPT = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'character_preview.js')
LAYER = {'x': 0, 'y': 0, 'w': 4, 'h': 4, 'ppu': 1, 'sx': 0, 'sy': 0}

DRAW = """
    var painted = [];
    global.window = {devicePixelRatio: 2};
    require(%s);
    var pen = {setTransform: function(a) { this.size = a; }, clearRect: function() {},
               drawImage: function(image) {
                   painted.push([image.src, this.size, this.globalCompositeOperation]); }};
    var preview = new window.CharacterPreview({width: 200, height: 200, getContext: function() { return pen; }}, {
        assetBase: '/character', look: %s});
    preview.manifests = %s;
    preview.image = function(skin) { return {complete: true, naturalWidth: 9, src: skin}; };
    preview.poses = {orientations: {'1': %s}};
    preview.draw();
    console.log(JSON.stringify(painted));"""

FLASH = """<swf><tags>
  <item type="DefineShape2Tag" shapeId="1"><shapeBounds Xmin="-40" Ymin="-60" Xmax="40" Ymax="0"/></item>
  <item type="DefineSpriteTag" spriteId="2"><subTags>
    <item type="PlaceObject2Tag" depth="1" placeFlagHasCharacter="true" characterId="1"/>
    <item type="ShowFrameTag"/></subTags></item>
  <item type="DefineSpriteTag" spriteId="3"><subTags>
    <item type="PlaceObject2Tag" depth="1" placeFlagHasCharacter="true" characterId="1"/>
    <item type="ShowFrameTag"/></subTags></item>
  <item type="DefineSpriteTag" spriteId="4"><subTags><item type="ShowFrameTag"/></subTags></item>
  <item type="DefineSpriteTag" spriteId="5"><subTags>
    <item type="PlaceObject2Tag" depth="1" placeFlagHasCharacter="true" characterId="2"
          placeFlagHasColorTransform="true"><colorTransform hasMultTerms="true" redMultTerm="0"/></item>
    <item type="PlaceObject2Tag" depth="2" placeFlagHasCharacter="true" characterId="1"
          placeFlagHasColorTransform="true"><colorTransform hasMultTerms="true" redMultTerm="128"/></item>
    <item type="PlaceObject2Tag" depth="3" placeFlagHasCharacter="true" characterId="4"
          placeFlagHasMatrix="true"><matrix translateX="20" translateY="40"/></item>
    <item type="PlaceObject2Tag" depth="4" placeFlagHasCharacter="true" characterId="3"/>
    <item type="PlaceObject2Tag" depth="5" placeFlagHasCharacter="true" characterId="1"
          placeFlagHasClipDepth="true" clipDepth="6"/>
    <item type="PlaceObject2Tag" depth="6" placeFlagHasCharacter="true" characterId="1"/>
    <item type="PlaceObject3Tag" depth="7" placeFlagHasCharacter="true" characterId="1" blendMode="3"/>
    <item type="ShowFrameTag"/>
    <item type="PlaceObject2Tag" depth="8" placeFlagHasCharacter="true" characterId="1"/></subTags></item>
  <item type="SymbolClassTag"><tags><item>2</item><item>3</item><item>4</item><item>5</item></tags>
    <names><item>color_2_Tete_1</item><item>colorGray_5_Tete_1</item><item>Chapeau_1</item>
           <item>Tete_1</item></names></item>
</tags></swf>"""
KINDS = {'color_2_Tete_1': 'ColoredSprite', 'colorGray_5_Tete_1': 'AdvancedColoredSprite',
         'Chapeau_1': 'EquipmentSprite', 'Tete_1': 'EquipmentSprite'}


def _baker():
    folder = os.path.join(os.path.dirname(settings.BASE_DIR), 'itemscraper')
    with mock.patch.object(sys, 'path', [folder] + sys.path):
        return importlib.import_module('bake_dofus2_bodies')


class ADofus2CharacterHasTheBodyItsClientDraws(SimpleTestCase):

    def _painted(self, look, manifests, *nodes):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        pose = {'nodes': [[node, 0] for node in nodes], 'places': [[1, 0, 0, 0, 1, 0]],
                'frames': [[value for at in range(len(nodes)) for value in (at, 0)]]}
        done = subprocess.run(
            ['node', '-e', DRAW % tuple(json.dumps(part) for part in (SCRIPT, look, manifests, pose))],
            capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return json.loads(done.stdout)

    def _flash(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'scripts').mkdir()
            Path(folder, 'tables.xml').write_text(FLASH, encoding='utf-8')
            for name, kind in KINDS.items():
                Path(folder, 'scripts', name + '.as').write_text(
                    'public dynamic class %s extends %s' % (name, kind), encoding='utf-8')
            return _baker().Flash(Path(folder, 'tables.xml'), folder)

    def test_a_hat_takes_the_size_of_the_head_that_wears_it(self):
        fits = {'Chapeau_1': {'2060': [1.5, 0, 0, 0, 1.5, 0], '0': [2, 0, 0, 0, 2, 0]}}
        skins = {'dofus2-7': {'Chapeau_1': [LAYER], 'fits': fits}}
        for head, placed, size in (('dofus2-2060', True, 1.5), ('dofus2-2068', True, 2), ('dofus2-2060', False, 1)):
            with self.subTest(head=head, placed=placed):
                look = {'body': 'dofus2-40', 'head': head, 'gear': {'Chapeau': 'dofus2-7'}, 'fits': placed}
                self.assertEqual([['dofus2-7', size, 'source-over']], self._painted(look, skins, 'Chapeau_1'))

    def test_a_piece_with_a_part_for_the_class_shows_that_part(self):
        look = {'body': 'dofus2-121', 'head': 'dofus2-2196', 'gear': {'Chapeau': 'dofus2-7'}, 'fits': True}
        half = dict(LAYER, ppu=2)
        for own, size in (('Chapeau_121_1', 0.5), ('Chapeau_120_1', 1)):
            with self.subTest(part=own):
                skins = {'dofus2-7': {'Chapeau_1': [LAYER], own: [half]}}
                self.assertEqual([['dofus2-7', size, 'source-over']], self._painted(look, skins, 'Chapeau_1'))

    def test_a_hat_the_client_moves_to_the_headband_is_drawn_there_alone(self):
        look = {'body': 'dofus2-40', 'head': 'dofus2-2060', 'gear': {'Chapeau': 'dofus2-7'}, 'fits': True}
        skins = {'dofus2-2060': {'Bandeau_1': [LAYER]}, 'dofus2-7': {
            'Chapeau_1': [LAYER], 'fits': {'Chapeau_1': {'2060': [1.5, 0, 0, 0, 1.5, 0, 'Bandeau_1']}}}}
        self.assertEqual([], self._painted(look, skins, 'Chapeau_1'))
        self.assertEqual([['dofus2-7', 1.5, 'source-over']], self._painted(look, skins, 'Bandeau_1'))

    def test_the_shading_of_a_body_darkens_what_is_under_it(self):
        skins = {'dofus2-40': {'Tronc_1': [LAYER, dict(LAYER, blend='multiply'), LAYER]}}
        self.assertEqual(['source-over', 'multiply', 'source-over'],
                         [row[2] for row in self._painted({'body': 'dofus2-40', 'gear': {}}, skins, 'Tronc_1')])

    def test_a_part_is_cut_where_its_colour_slot_changes(self):
        baker, flash = _baker(), self._flash()
        rows = flash.layers(5)
        self.assertEqual([2, None, ('Chapeau_1', (1.0, 0.0, 0.0, 1.0, 1.0, 2.0)), 5, None, None],
                         [row if isinstance(row, tuple) else row[0].slot for row in rows])
        self.assertEqual([(baker.GREY,), ()], [rows[0][0].colours, rows[3][0].colours])
        self.assertEqual((0.5, 1.0, 1.0, 1.0), rows[1][0].colours[0][0])
        self.assertEqual([0, 1], [len(rows[at][0].masks) for at in (1, 4)])
        self.assertEqual([None, 'multiply'], [rows[at][0].blend and rows[at][0].blend[0] for at in (4, 5)])

    def test_a_part_that_mirrors_a_direction_that_is_not_drawn_brings_it_along(self):
        names = 'Queue_0', 'Queue_1', 'Queue_3', 'Queue_4', 'color_2_Queue_4', 'Chapeau_1'
        flash = SimpleNamespace(
            names={name: at for at, name in enumerate(names)}, sprites=range(5),
            kind=lambda number: 'ColoredSprite' if number == 4 else 'EquipmentSprite',
            layers=lambda number: [('Queue_4', (-1.0, 0.0, 0.0, 1.0, 0.0, 0.0))] if number == 0 else [['leaf']])
        held = _baker().held_parts
        self.assertEqual({'Queue_0', 'Queue_1', 'Queue_4'}, set(held(flash)))
        self.assertEqual({'Queue_0', 'Queue_4'}, set(held(flash, {'Queue_0', 'pose0_0'})))

    def test_the_browser_colours_what_the_client_paints_flat(self):
        baker = _baker()
        self.assertEqual('<path fill="#7f7f7f"/>', baker.recoloured('<path fill="#12ab00"/>', (baker.GREY,)))
        dim = (0.5, 1.0, 1.0, 0.25), (0.0, 0.0, 16.0, 0.0)
        self.assertEqual('<g opacity="0.25"><path stroke="#09ab10"/></g>',
                         baker.recoloured('<path stroke="#12ab00"/>', (dim,)))

    def test_the_drawings_come_back_from_the_sheet_where_they_were(self):
        baker, sheet = _baker(), _baker().Sheet('resvg')
        sheet.cells = [(-3, -5, 8, 6, ''), (10, 0, 4, 4, ''), (0, 0, 4, 4, '')]

        def draw(command, **_options):
            picture = Image.new('RGBA', (64, 24))
            picture.paste((9, 9, 9, 255), (4, 8, 12, 12))
            picture.paste((5, 5, 5, 255), (32, 0, 48, 16))
            picture.save(command[-1])

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(baker.subprocess, 'run', draw):
            first, second, empty = sheet.pictures(folder)
        self.assertEqual({'x': -2, 'y': 3, 'w': 12, 'h': 8, 'ppu': 4}, first[1])
        self.assertEqual(({'x': 10, 'y': 0, 'w': 20, 'h': 20, 'ppu': 4}, (5, 5, 5, 255)),
                         (second[1], second[0].getpixel((2, 2))))
        self.assertIsNone(empty)

    def test_a_place_turns_and_grows_the_piece_for_who_wears_it(self):
        def change(turn, size, moved):
            return {'x': 1.0, 'y': 2.0, 'scaleX': size, 'scaleY': size, 'rotation': turn, 'overrideClip': moved}
        record = {'clip': ['Chapeau_1', 'Chapeau_1', 'Chapeau_1'], 'skin': [0, 2060, 9],
                  'transformation': [change(0, 1.1, ''), change(90, 2.0, 'Bandeau_1'), change(0, 1.0, '')]}
        self.assertEqual({'Chapeau_1': {'0': [1.1, 0, 1.0, 0, 1.1, -2.0],
                                        '2060': [0, 2.0, 1.0, -2.0, 0, -2.0, 'Bandeau_1']}},
                         _baker().fits_of(record, {2060}))

    def test_a_class_look_is_the_one_of_the_client_with_its_first_head(self):
        breeds = [{'id': 4, 'maleLook': '{1|40||140}', 'femaleLook': '{77|41||155}', 'maleColors': [0x0a0b0c, 1],
                   'femaleColors': []}]
        heads = [{'breed': 4, 'gender': 0, 'order': 1, 'skins': '2061'},
                 {'breed': 4, 'gender': 0, 'order': 0, 'skins': '2060'},
                 {'breed': 4, 'gender': 1, 'order': 0, 'skins': '2068'}]
        self.assertEqual({'4-0': {'body': 40, 'head': 2060, 'scale': '140', 'colors': ['0a0b0c', '000001']}},
                         _baker().class_looks(breeds, heads))


@override_settings(CHARACTER_PREVIEW=True)
class AVersionStandsInTheBodyOfItsOwnGame(SimpleTestCase):

    def _look(self, version, baked=True, char_class='Iop', colors='', solution=None):
        def has(name, stamps):
            return baked and str(name).startswith('dofus2-')
        with mock.patch.multiple(character_look, has_pose=has, has_skin=has):
            return character_look.get_character_look(
                SimpleNamespace(char_class=char_class, gender=0, colors=colors, hidden_parts=''), solution, version)

    def test_dofus_2_and_touch_wear_their_own_body_head_and_five_colours(self):
        for version in ('dofus2', 'touch', 'touchbeta'):
            with self.subTest(version=version):
                look = self._look(version)
                self.assertEqual(('dofus2-80', 'dofus2-80', 'dofus2-2124', None, version == 'dofus2'),
                                 tuple(look[part] for part in ('bones', 'body', 'head', 'stance', 'fits')))
                self.assertEqual([[255, 210, 124], [249, 146, 43], [255, 255, 225], [44, 103, 112], [222, 50, 7]],
                                 [look['colors'][slot] for slot in range(1, 6)])
                self.assertEqual(5, len(look['colors']))

    def test_the_other_games_and_a_body_that_is_not_baked_keep_the_one_of_dofus_3(self):
        for version, baked, char_class, body in (('dofus3', True, 'Iop', 80), ('beta', True, 'Iop', 80),
                                                 ('dofus2', False, 'Iop', 80), ('touch', True, 'Bellaphone', 6245)):
            with self.subTest(version=version, baked=baked):
                look = self._look(version, baked, char_class)
                self.assertEqual((body, 6), (look['body'], len(look['colors'])))

    def test_a_rider_keeps_the_body_that_can_sit(self):
        mount = {'bone': 9, 'colors': [], 'scale': 100, 'slot': character_look.RIDER_SLOT}
        pet = SimpleNamespace(slot='pet', id=1, item_added=True)
        with mock.patch.multiple(character_look, mount_look=lambda *_row: mount,
                                 has_bone=lambda *args, **kwargs: True, get_structure=mock.DEFAULT):
            look = self._look('dofus2', solution=SimpleNamespace(item_list=[pet]))
        self.assertEqual((character_look.RIDER_BONES, 80, 6), (look['bones'], look['body'], len(look['colors'])))

    def test_only_a_piece_of_dofus_3_hides_parts_by_the_list_of_its_client(self):
        covers = {'covers': [{'Oreille_': '1'}], 'skins': {'7': {'': 0}}}
        worn = SimpleNamespace(item_list=[SimpleNamespace(slot='hat', id=1, item_added=True)])
        for skin, hidden in ((7, []), ('7', ['Oreille_1'])):
            with self.subTest(skin=skin), mock.patch.object(character_look, '_covers', covers), \
                    mock.patch.object(character_look, 'art_of', lambda number, _version, stamps: (
                        'dofus2-7' if number == 7 else 7)), \
                    mock.patch.object(character_look, 'get_structure') as structure:
                structure.return_value.get_item_by_id.return_value = SimpleNamespace(skin=skin)
                self.assertEqual(hidden, self._look('dofus2', solution=worn)['covered'])

    def test_the_colours_a_player_picks_are_kept_by_their_number(self):
        five, six = ('0a0b0c,' * 5).strip(','), ('0a0b0c,' * 6).strip(',')
        self.assertEqual([5, 6, 0], [len(character_look.read_colors(raw)) for raw in (five, six, '0a0b0c')])
        self.assertEqual([10, 11, 12], self._look('dofus2', colors=five)['colors'][5])
        self.assertEqual([222, 50, 7], self._look('dofus2', colors=six)['colors'][5])
        self.assertEqual([10, 11, 12], self._look('dofus3', colors=six)['colors'][6])
        self.assertNotEqual([10, 11, 12], self._look('dofus3', colors=five)['colors'][5])
