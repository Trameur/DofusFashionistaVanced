#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bake the bodies, heads and standing poses Dofus 2 draws itself into the preview's cache.

    python itemscraper/bake_dofus2_bodies.py --ffdec-jar ffdec.jar --java java --resvg resvg

Run it after bake_dofus2_skins.py. The client draws a character as the parts its standing
pose names, each from the last skin of the look that holds it. A part is cut here where
the colour slot changes, so the player's colours are applied in the browser. The pieces
those colours tint are drawn the same way.

The client also moves and resizes a piece for the head or the body that wears it: every
baked piece gets those places for the class looks, under "fits".
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from collections import namedtuple
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (ROOT / 'fashionsite', ROOT / 'fashionistapulp', HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
from bake_dofus2_skins import (LARGEST, TINTED, client_file, client_skins, flash_of,  # noqa: E402
                               folder_of, has_skin, newest_dump, worn_numbers)
from chardata.character_assets import (ATLAS_NAME, PAD, PIXELS_PER_UNIT, POSE_FORMAT,  # noqa: E402
                                       SKIN_FORMAT, pack_atlas, pose_of)
from client_data_dofus2 import read_table  # noqa: E402
from store_dofus2_spell_icons import read_d2p  # noqa: E402

LOOKS = ROOT / 'fashionsite' / 'chardata' / 'data' / 'breed_looks_dofus2.json'
POSES = 'content/gfx/sprites/bones0.d2p', '1-statique.swl'
DIRECTIONS = '01256'
PART = re.compile(r'^[A-Za-z]\w*_[%s]$' % DIRECTIONS)
SUPERCLASS = re.compile(r'public (?:dynamic )?class \w+ extends (\w+)')
PAINT = re.compile(r'((?:fill|stroke|stop-color)=")#([0-9a-fA-F]{6})"')
HAIRLINE = re.compile(r'(ffdec:has-small-stroke="true"[^>]*? stroke-width=")1\.0"')
BLENDS = {3: 'multiply', 4: 'screen', 5: 'lighten', 6: 'darken', 7: 'difference', 8: 'lighter', 13: 'overlay',
          14: 'hard-light'}
UNDRAWN = ('CarriedSprite', 'DisplayInfoSprite')
ONE = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
GREY = (0, 0, 0, 1), (127, 127, 127, 0)
SHEET = 4096

Item = namedtuple('Item', 'number matrix colour clip depth blend')
Leaf = namedtuple('Leaf', 'number matrix slot colours masks blend')


def times(a, b):
    """The Flash matrix that applies b, then a."""
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3],
            a[1] * b[2] + a[3] * b[3], a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def place_of(matrix):
    """A Flash matrix, whose y goes down, the way the preview writes a place."""
    a, b, c, d, x, y = matrix
    return [round(value, 4) + 0.0 for value in (a, -c, x, -b, d, -y)]


def _matrix(node):
    def read(name, wanted, default):
        return float(node.get(name, default)) if node.get(wanted) == 'true' else default
    if node is None:
        return ONE
    return (read('scaleX', 'hasScale', 1.0), read('rotateSkew0', 'hasRotate', 0.0),
            read('rotateSkew1', 'hasRotate', 0.0), read('scaleY', 'hasScale', 1.0),
            float(node.get('translateX', 0)) / 20, float(node.get('translateY', 0)) / 20)


def _colour(node):
    """(factors, additions) over red, green, blue and alpha, or None."""
    if node is None:
        return None
    times_, plus = node.get('hasMultTerms') == 'true', node.get('hasAddTerms') == 'true'
    channels = 'red', 'green', 'blue', 'alpha'
    return (tuple(float(node.get(name + 'MultTerm', 256)) / 256 if times_ else 1.0 for name in channels),
            tuple(float(node.get(name + 'AddTerm', 0)) if plus else 0.0 for name in channels))


def first_frame(sprite):
    """What a sprite shows first, from the back to the front."""
    held = {}
    for tag in sprite.find('subTags'):
        kind, depth = tag.get('type'), int(tag.get('depth', 0))
        if kind == 'ShowFrameTag':
            break
        if kind.startswith('RemoveObject'):
            held.pop(depth, None)
        elif kind.startswith('PlaceObject') and tag.get('placeFlagHasCharacter') == 'true':
            held[depth] = Item(int(tag.get('characterId')),
                               _matrix(tag.find('matrix') if tag.get('placeFlagHasMatrix') == 'true' else None),
                               _colour(tag.find('colorTransform')
                                       if tag.get('placeFlagHasColorTransform') == 'true' else None),
                               int(tag.get('clipDepth', 0)) if tag.get('placeFlagHasClipDepth') == 'true' else 0,
                               depth, int(tag.get('blendMode', 0)))
    return [held[depth] for depth in sorted(held)]


class Flash(object):
    """The drawings of one Flash file, from the tables and pictures ffdec writes of it."""

    def __init__(self, tables, exported):
        self.sprites, self.bounds, self.names = {}, {}, {}
        for tag in ElementTree.parse(tables).getroot().find('tags'):
            kind = tag.get('type')
            if kind == 'DefineSpriteTag':
                self.sprites[int(tag.get('spriteId'))] = first_frame(tag)
            elif kind.startswith('DefineShape'):
                box = tag.find('shapeBounds')
                self.bounds[int(tag.get('shapeId'))] = [float(box.get(side)) / 20
                                                        for side in ('Xmin', 'Ymin', 'Xmax', 'Ymax')]
            elif kind == 'SymbolClassTag':
                self.names.update((name.text, int(number.text))
                                  for number, name in zip(tag.find('tags'), tag.find('names')))
        self.name_of = {number: name for name, number in self.names.items()}
        self.kinds = {}
        for script in Path(exported, 'scripts').rglob('*.as'):
            found = SUPERCLASS.search(script.read_text(encoding='utf-8', errors='replace'))
            self.kinds[script.stem] = found.group(1) if found else ''
        self.shapes = Path(exported, 'shapes')

    def kind(self, number):
        return self.kinds.get(self.name_of.get(number, '').rsplit('.', 1)[-1])

    def paint_list(self, number, matrix=ONE, slot=None, colours=(), masks=(), blend=None):
        """What a drawing shows, from the back: leaves, and (name, matrix) of the parts
        another skin may draw."""
        if number not in self.sprites:
            if number in self.bounds:
                yield Leaf(number, matrix, slot, colours, masks, blend)
            return
        covered, mask = 0, ()
        for item in self.sprites[number]:
            kind, placed = self.kind(item.number), times(matrix, item.matrix)
            if item.depth > covered:
                mask = ()
            if item.clip:
                covered, mask = item.clip, (tuple(self.paint_list(item.number, placed)),)
            elif kind == 'EquipmentSprite':
                yield self.name_of[item.number], placed
            elif kind not in UNDRAWN:
                own, over = slot, (item.colour,) if item.colour else ()
                if kind in ('ColoredSprite', 'AdvancedColoredSprite'):
                    index = self.name_of[item.number].split('_')[1]
                    own, over = (int(index) if index.isdigit() else slot), ()
                    if kind == 'ColoredSprite' and index.isdigit():
                        over = (GREY,)
                yield from self.paint_list(
                    item.number, placed, own, over + colours, masks + mask,
                    (BLENDS[item.blend], id(item)) if item.blend in BLENDS else blend)

    def layers(self, number):
        """The paint list, with the neighbours of one slot and one blend together."""
        out, last = [], None
        for row in self.paint_list(number):
            key = (row.slot, row.blend) if isinstance(row, Leaf) else None
            if key is None:
                out.append(row)
            elif key == last:
                out[-1].append(row)
            else:
                out.append([row])
            last = key
        return out

    def box(self, leaf):
        left, top, right, bottom = self.bounds[leaf.number]
        a, b, c, d, x, y = leaf.matrix
        across = [a * u + c * v + x for u in (left, right) for v in (top, bottom)]
        down = [b * u + d * v + y for u in (left, right) for v in (top, bottom)]
        return min(across), min(down), max(across), max(down)


def recoloured(vector, colours):
    """The vector with its paints through each (factors, additions), the nearest first."""
    for factors, additions in colours:
        def paint(found):
            read = [int(found.group(2)[at:at + 2], 16) for at in (0, 2, 4)]
            return '%s#%02x%02x%02x"' % ((found.group(1),) + tuple(
                max(0, min(255, round(value * factor + plus)))
                for value, factor, plus in zip(read, factors, additions)))
        vector = PAINT.sub(paint, vector)
        if factors[3] != 1:
            vector = '<g opacity="%g">%s</g>' % (factors[3], vector)
    return vector


class Sheet(object):
    """Many drawings on one picture, so that the vector program runs once a skin."""

    def __init__(self, resvg):
        self.resvg, self.cells, self.made = resvg, [], 0

    def vector(self, flash, leaf, defs):
        self.made += 1
        text = (flash.shapes / ('%d.svg' % leaf.number)).read_text(encoding='utf-8')
        origin = [float(value) for value in
                  re.search(r'<g transform="matrix\(([^)]*)\)"', text).group(1).split(',')]
        text = text[text.index('>', text.index('<svg')) + 1:text.rindex('</svg>')]
        prefix = 's%d_' % self.made
        text = text.replace('id="', 'id="' + prefix).replace('url(#', 'url(#' + prefix)
        text = text.replace('xlink:href="#', 'xlink:href="#' + prefix)
        text = HAIRLINE.sub(r'\g<1>%g"' % (1 / PIXELS_PER_UNIT), text)
        text = text.replace(' vector-effect="non-scaling-stroke"', '')
        text = '<g transform="matrix(%s) translate(%g,%g)">%s</g>' % (
            ','.join('%.6g' % value for value in leaf.matrix), -origin[4], -origin[5],
            recoloured(text, leaf.colours))
        for mask in leaf.masks:
            self.made += 1
            defs.append('<mask id="m%d" maskUnits="userSpaceOnUse" x="-999" y="-999" width="1998" height="1998"'
                        ' mask-type="alpha">%s</mask>'
                        % (self.made, ''.join(self.vector(flash, inner, defs) for inner in mask
                                              if isinstance(inner, Leaf))))
            text = '<g mask="url(#m%d)">%s</g>' % (self.made, text)
        return text

    def add(self, flash, leaves):
        """The number of the drawing, or None when it has no size."""
        boxes = [flash.box(leaf) for leaf in leaves]
        left, top = (math.floor(min(box[side] for box in boxes)) - 1 for side in (0, 1))
        right, bottom = (math.ceil(max(box[side] for box in boxes)) + 1 for side in (2, 3))
        if max(right - left, bottom - top) > LARGEST:
            return None
        defs = []
        text = ''.join(self.vector(flash, leaf, defs) for leaf in leaves)
        self.cells.append((left, top, right - left, bottom - top, '<defs>%s</defs>%s' % (''.join(defs), text)))
        return len(self.cells) - 1

    def pictures(self, folder):
        """(image, bounds) of each drawing, None for one that shows nothing."""
        x = y = row = 0
        spots, scale = [], PIXELS_PER_UNIT
        for left, top, across, down, _ in self.cells:
            across, down = round(across * scale), round(down * scale)
            if x and x + across > SHEET:
                x, y, row = 0, y + row, 0
            spots.append((x, y, across, down))
            x, row = x + across, max(row, down)
        if not spots:
            return []
        width, height = max(spot[0] + spot[2] for spot in spots), y + row
        source, target = Path(folder, 'sheet.svg'), Path(folder, 'sheet.png')
        source.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
            ' xmlns:ffdec="https://www.free-decompiler.com/flash" width="%d" height="%d">%s</svg>'
            % (width, height, ''.join(
                '<svg x="%d" y="%d" width="%d" height="%d" viewBox="%g %g %g %g">%s</svg>'
                % (spot + cell[:4] + cell[4:]) for spot, cell in zip(spots, self.cells))), encoding='utf-8')
        subprocess.run([self.resvg, str(source), str(target)], check=True, capture_output=True, timeout=900)
        out = []
        with Image.open(target) as opened:
            sheet = opened.convert('RGBA')
        for (across, down, wide, high), (left, top, *_) in zip(spots, self.cells):
            drawn = sheet.crop((across, down, across + wide, down + high))
            box = drawn.getbbox()
            if box is None:
                out.append(None)
                continue
            image = Image.new('RGBA', (box[2] - box[0] + PAD * 2, box[3] - box[1] + PAD * 2))
            image.paste(drawn.crop(box), (PAD, PAD))
            out.append((image, {'x': round(left + box[0] / scale, 4), 'y': round(-top - box[1] / scale, 4),
                                'w': image.width, 'h': image.height, 'ppu': scale}))
        return out


def bake(flash, parts, resvg, folder):
    """Images by (part, layer) and the manifest of `parts`, a paint list by name."""
    sheet, plan = Sheet(resvg), {}
    for name, rows in parts.items():
        plan[name] = [{'node': row[0], 'm': place_of(row[1])} if isinstance(row, tuple)
                      else (sheet.add(flash, row), row[0].slot, row[0].blend) for row in rows]
    pictures, images, manifest = sheet.pictures(folder), {}, {}
    for name, rows in plan.items():
        manifest[name] = layers = []
        for row in rows:
            if isinstance(row, dict):
                layers.append(row)
                continue
            number, slot, blend = row
            if number is None or pictures[number] is None:
                continue
            image, bounds = pictures[number]
            images[name, len(layers)] = image
            layers.append(dict(bounds, **({'slot': slot} if slot else {}), **({'blend': blend[0]} if blend else {})))
    return images, manifest


def write(images, manifest, folder):
    atlas, places = pack_atlas(images)
    for (name, at), (x, y) in places.items():
        manifest[name][at].update(sx=x, sy=y)
    os.makedirs(folder, exist_ok=True)
    atlas.save(os.path.join(folder, ATLAS_NAME), lossless=True, method=4)
    save_manifest(manifest, folder)


def save_manifest(manifest, folder):
    with open(os.path.join(folder, 'parts-v%d.json' % SKIN_FORMAT), 'w', encoding='utf-8') as handle:
        json.dump(manifest, handle, separators=(',', ':'))


def standing_pose(bones, body):
    """(pose by direction, the drawings that are in the pose itself) of one body."""
    directions, drawings = {}, {}
    for direction in DIRECTIONS:
        number = bones.names.get('AnimStatique%s_%s' % (body, direction))
        if number is None:
            continue
        rows = []
        for at, row in enumerate(bones.layers(number)):
            if isinstance(row, tuple):
                rows.append((row[0], 0, place_of(row[1])))
            else:
                name = 'pose%d_%s' % (at, direction)
                drawings[name] = [row]
                rows.append((name, 0, place_of(ONE)))
        directions[direction] = pose_of([rows])
    return directions, drawings


def held_parts(flash, wanted=None):
    """The paint list of each part of `wanted`, or of every drawn direction, and of the
    parts those hold: one side is often the mirror of a direction that is not drawn."""
    kept, left = {}, sorted(filter(PART.match, flash.names) if wanted is None else wanted, reverse=True)
    while left:
        name = left.pop()
        number = flash.names.get(name)
        if name in kept or number not in flash.sprites:
            continue
        if flash.kind(number) not in ('ColoredSprite', 'AdvancedColoredSprite'):
            kept[name] = flash.layers(number)
            left += [row[0] for row in kept[name] if isinstance(row, tuple)]
    return kept


def class_looks(breeds, heads):
    """{'<breed>-<gender>': body, first head, scale and own colours} of the client."""
    looks = {}
    for breed in breeds:
        for gender, sex in enumerate(('male', 'female')):
            fields = breed[sex + 'Look'].strip('{}').split('|')
            first = sorted((head for head in heads if head['breed'] == breed['id'] and head['gender'] == gender),
                           key=lambda head: head['order'])[:1]
            if first and fields[0] == '1':
                looks['%d-%d' % (breed['id'], gender)] = {
                    'body': int(fields[1]), 'head': int(first[0]['skins']), 'scale': fields[3],
                    'colors': ['%06x' % (colour & 0xffffff) for colour in breed[sex + 'Colors']]}
    return looks


def fits_of(record, wearers):
    """Part -> {skin that wears it: its place, and the node it goes to when not its own}."""
    fits = {}
    for part, skin, change in zip(record['clip'], record['skin'], record['transformation']):
        if skin and skin not in wearers:
            continue
        turn = math.radians(change['rotation'])
        place = place_of((change['scaleX'] * math.cos(turn), change['scaleX'] * math.sin(turn),
                          -change['scaleY'] * math.sin(turn), change['scaleY'] * math.cos(turn),
                          change['x'], change['y']))
        moved = change['overrideClip']
        fits.setdefault(part, {})[str(skin)] = place + (
            [moved] if moved and moved != 'null' and moved != part else [])
    return fits


def opened(args, sources, folder):
    """Number -> Flash, for the packed files of `sources`."""
    files, exported = Path(folder, 'flash'), Path(folder, 'exported')
    files.mkdir()
    for name, content in sources.items():
        (files / ('%s.swf' % name)).write_bytes(content)
    ffdec = [args.java, '-Xmx3g', '-jar', args.ffdec_jar]
    subprocess.run([*ffdec, '-format', 'shape:svg,script:as', '-export', 'shape,script', str(exported), str(files)],
                   check=True, capture_output=True, timeout=3600)
    for name in sources:
        subprocess.run([*ffdec, '-swf2xml', str(files / ('%s.swf' % name)), str(files / ('%s.xml' % name))],
                       check=True, capture_output=True, timeout=600)
        folder_ = exported / ('%s.swf' % name)
        yield name, Flash(files / ('%s.xml' % name), folder_ if folder_.is_dir() else exported)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-dir', help='the 2.73 dump; the newest one by default')
    parser.add_argument('--out', default=str(ROOT / 'character_cache'))
    parser.add_argument('--ffdec-jar', default=os.environ.get('FFDEC_JAR'), required=not os.environ.get('FFDEC_JAR'))
    parser.add_argument('--java', default=os.environ.get('JAVA_EXE', 'java'))
    parser.add_argument('--resvg', default=os.environ.get('RESVG_EXE', 'resvg'))
    parser.add_argument('--again', action='store_true', help='draw what is already on disk too')
    args = parser.parse_args()
    raw_dir = Path(args.raw_dir) if args.raw_dir else newest_dump()
    parts = os.path.join(args.out, 'parts')

    def table(name):
        return read_table(client_file(raw_dir, 'data/common/%s.d2o' % name).read_bytes())

    looks = class_looks(table('Breeds'), table('Heads'))
    LOOKS.write_bytes(json.dumps(looks, indent=1, sort_keys=True).encode('utf-8') + b'\n')
    bodies = {look['body'] for look in looks.values()}
    wearers = bodies | {look['head'] for look in looks.values()}

    packed = client_skins(raw_dir, sorted(wearers | set(worn_numbers())))
    flash = {number: flash_of(data) for number, data in packed.items()}
    wanted = [number for number in sorted(flash)
              if number in wearers or any(TINTED.match(name) for name in flash[number][0])]
    archive, name = POSES
    packed, _, entries = read_d2p(client_file(raw_dir, archive))
    offset, size = entries[name]
    sources = {'poses': flash_of(packed[offset:offset + size])[1]}
    sources.update((number, flash[number][1]) for number in wanted if args.again or not has_skin(parts, number))
    os.makedirs(os.path.join(args.out, 'poses'), exist_ok=True)
    drawn = 0
    with tempfile.TemporaryDirectory() as folder:
        for number, skin in opened(args, sources, folder):
            if number == 'poses':
                bones = skin
                continue
            images, manifest = {}, {}
            if number in bodies:
                directions, drawings = standing_pose(bones, number)
                nodes = {node[0] for pose in directions.values() for node in pose['nodes']}
                images, manifest = bake(bones, drawings, args.resvg, folder)
                with open(os.path.join(args.out, 'poses', 'dofus2-%d-v%d.json' % (number, POSE_FORMAT)), 'w',
                          encoding='utf-8') as handle:
                    json.dump({'frameRate': 1, 'orientations': directions}, handle, separators=(',', ':'))
            held = bake(skin, held_parts(skin, nodes if number in bodies else None), args.resvg, folder)
            images.update(held[0])
            manifest.update(held[1])
            if images:
                write(images, manifest, folder_of(parts, number))
                drawn += 1
    placed = 0
    for record in table('SkinPositions'):
        folder = folder_of(parts, record['id'])
        if has_skin(parts, record['id']):
            with open(os.path.join(folder, 'parts-v%d.json' % SKIN_FORMAT), encoding='utf-8') as handle:
                manifest = json.load(handle)
            manifest['fits'] = fits_of(record, wearers)
            save_manifest(manifest, folder)
            placed += 1
    print('dofus2: %d class looks, %d skins drawn, %d pieces placed by who wears them' % (len(looks), drawn, placed))


if __name__ == '__main__':
    main()
