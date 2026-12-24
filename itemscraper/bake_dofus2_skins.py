#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bake the equipment Dofus 2 draws itself into the preview's cache, as dofus2-<number>.

    python itemscraper/bake_dofus2_skins.py --ffdec-jar ffdec.jar --java java

A skin number names the same piece in Dofus 2 and Dofus 3, drawn again for the
second. The Dofus 2 client keeps its own in the skin archives of its sprite
folder, one Flash file per number, fetched once and kept beside the dump.

bake_dofus2_bodies.py draws the bodies, and the pieces the player's colours tint. A skin already on
disk is left alone, so a run that was stopped goes on; --again draws them all.
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import struct
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (ROOT / 'fashionsite', ROOT / 'fashionistapulp', HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
import cytrus_cdn  # noqa: E402
from bake_touch_skins import write_skin  # noqa: E402
from chardata.character_assets import PAD, PIXELS_PER_UNIT, SHARED_NODE, SKIN_FORMAT  # noqa: E402
from store_dofus2_spell_icons import _client_manifest, read_d2p  # noqa: E402
from store_item_skins import VISIBLE_TYPES, get_items_db_path  # noqa: E402
from version_tags import version_key  # noqa: E402

CLIENT_ARCHIVE = 'content/gfx/sprites/skins.d2p'
READERS = ('dofus2', 'touch', 'touchbeta')
SKIN_HEADER = 0x4c
TINTED = re.compile(r'^color(gray)?_\d', re.IGNORECASE)
PIECE = re.compile(r'^DefineSprite_\d+_([A-Za-z]+(?:_\d+)?_\d)$')
PLACE = re.compile(r'<g transform="matrix\(([^)]*)\)"')
SIZE = re.compile(r'height="([\d.]+)px" width="([\d.]+)px"')
LARGEST = 600
BATCH = 120


def flash_of(data):
    """(piece names, Flash file) of one packed skin."""
    if not data or data[0] != SKIN_HEADER:
        raise ValueError('not a packed skin')
    count, = struct.unpack_from('>I', data, 6)
    position, names = 10, []
    for _ in range(count):
        length, = struct.unpack_from('>H', data, position)
        names.append(data[position + 2:position + 2 + length].decode('utf-8'))
        position += 2 + length
    return names, data[position:]


def client_file(raw_dir, name):
    """The path of a file of the client, fetched once and kept beside the dump."""
    path = raw_dir.joinpath(*PurePosixPath(name).parts)
    if not path.exists():
        entry = cytrus_cdn.find_file(_client_manifest(raw_dir), name)
        if entry is None:
            raise LookupError('%s: not in the client manifest' % name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(cytrus_cdn.fetch_file(entry))
    return path


def client_skins(raw_dir, wanted):
    """Number -> packed skin, from the chain of archives the client reads."""
    found, name = {}, CLIENT_ARCHIVE
    while name:
        packed, properties, entries = read_d2p(client_file(raw_dir, name))
        for number in wanted:
            if number not in found and '%d.swl' % number in entries:
                offset, size = entries['%d.swl' % number]
                found[number] = packed[offset:offset + size]
        link = properties.get('link')
        name = str(PurePosixPath(name).parent / link) if link else None
    return found


def place_of(vector, picture):
    """(left, top) of an exported picture in the units of the preview, or None.

    A glow or a blur widens the picture alone, by as many whole units on each side."""
    place, size = PLACE.search(vector), SIZE.search(vector)
    if place is None or size is None or max(float(size.group(1)), float(size.group(2))) > LARGEST:
        return None
    matrix = [float(value) for value in place.group(1).split(',')]
    across, down = (round((drawn / PIXELS_PER_UNIT - float(shown)) / 2)
                    for drawn, shown in zip(picture.size, (size.group(2), size.group(1))))
    return -matrix[4] - across, matrix[5] + down


def exported(args, kind, source, folder, *options):
    """Every sprite of the Flash files of `source`, as `kind` files under `folder`."""
    subprocess.run([args.java, '-Xmx3g', '-jar', args.ffdec_jar, *options, '-format', 'sprite:' + kind,
                    '-export', 'sprite', str(folder), str(source)], capture_output=True, timeout=1800)


def pieces_of(vectors, pictures):
    """Piece name -> (image, bounds) of one skin: the vector file says where the piece
    goes, the picture keeps the blends and colour effects the vector file loses."""
    pieces = {}
    for sprite in sorted(Path(vectors).iterdir()):
        name, vector, drawn = PIECE.match(sprite.name), sprite / '1.svg', Path(pictures) / sprite.name / '1.png'
        if name is None or not vector.exists() or not drawn.exists():
            continue
        with Image.open(drawn) as opened:
            image = opened.convert('RGBA')
        place = place_of(vector.read_text(encoding='utf-8')[:3000], image)
        if place is None or not image.getbbox():
            continue
        padded = Image.new('RGBA', (image.width + PAD * 2, image.height + PAD * 2))
        padded.paste(image, (PAD, PAD))
        pieces[name.group(1)] = padded, {'x': round(place[0], 4), 'y': round(place[1], 4), 'w': padded.width,
                                         'h': padded.height, 'ppu': PIXELS_PER_UNIT}
    return pieces


def emptied_by(names, pictures):
    """The nodes a skin names without drawing anything: nothing shows there."""
    drawn = set()
    for sprite in Path(pictures).iterdir():
        if (sprite / '1.png').exists():
            with Image.open(sprite / '1.png') as opened:
                if opened.convert('RGBA').getbbox():
                    drawn.add(sprite.name.split('_', 2)[-1])
    emptied = {name for name in names if SHARED_NODE.match(name) and name not in drawn}
    # The heads of Dofus 3 cut the one plait of Dofus 2 in up to three.
    return sorted(emptied.union(*({name.replace('Natte_', part) for part in ('NatteB_', 'Natte_Basse_')}
                                  for name in emptied if name.startswith('Natte_'))))


def worn_numbers():
    numbers = set()
    for version in READERS:
        connection = sqlite3.connect('file:%s?mode=ro' % get_items_db_path(version), uri=True)
        numbers.update(row[0] for row in connection.execute(
            'SELECT i.skin FROM items i JOIN item_types t ON t.id = i.type WHERE t.name IN (%s)'
            % ','.join('?' * len(VISIBLE_TYPES)), VISIBLE_TYPES) if isinstance(row[0], int))
        connection.close()
    return sorted(numbers)


def newest_dump():
    return max((path for path in (HERE / 'raw').iterdir() if path.is_dir() and path.name.startswith('2.')),
               key=lambda path: version_key(path.name))


def folder_of(out, number):
    return os.path.join(out, 'dofus2-%d' % number)


def has_skin(out, number):
    return os.path.exists(os.path.join(folder_of(out, number), 'parts-v%d.json' % SKIN_FORMAT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-dir', help='the 2.73 dump; the newest one by default')
    parser.add_argument('--out', default=str(ROOT / 'character_cache' / 'parts'))
    parser.add_argument('--ffdec-jar', default=os.environ.get('FFDEC_JAR'), required=not os.environ.get('FFDEC_JAR'))
    parser.add_argument('--java', default=os.environ.get('JAVA_EXE', 'java'))
    parser.add_argument('--again', action='store_true', help='draw the skins already on disk too')
    args = parser.parse_args()
    raw_dir = Path(args.raw_dir) if args.raw_dir else newest_dump()
    wanted = worn_numbers()
    packed = client_skins(raw_dir, wanted)
    flash = {}
    for number, data in packed.items():
        names, content = flash_of(data)
        if not any(TINTED.match(name) for name in names):
            flash[number] = names, content
    numbers = [number for number in sorted(flash) if args.again or not has_skin(args.out, number)]
    drawn = 0
    for start in range(0, len(numbers), BATCH):
        with tempfile.TemporaryDirectory() as temporary:
            source, vectors, pictures = (Path(temporary) / name for name in ('flash', 'vectors', 'pictures'))
            source.mkdir()
            for number in numbers[start:start + BATCH]:
                (source / ('%d.swf' % number)).write_bytes(flash[number][1])
            exported(args, 'svg', source, vectors)
            exported(args, 'png', source, pictures, '-zoom', '%g' % PIXELS_PER_UNIT)
            for number in numbers[start:start + BATCH]:
                name = '%d.swf' % number
                pieces = pieces_of(vectors / name, pictures / name) if (vectors / name).is_dir() else {}
                if pieces:
                    write_skin(pieces, folder_of(args.out, number),
                               emptied_by(flash[number][0], pictures / name))
                    drawn += 1
    print('dofus2: %d skins drawn, %d already on disk, %d tinted by the player, %d empty, %d not in the client'
          % (drawn, len(flash) - len(numbers), len(packed) - len(flash), len(numbers) - drawn,
             len(wanted) - len(packed)))


if __name__ == '__main__':
    main()
