#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bake the skins only Touch has into the preview's cache, as touch-<number>.

    python itemscraper/bake_touch_skins.py

The atlases come from download_touch_skins.py. The placement of their pieces is
the .json the client reads beside each of them.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (ROOT / 'fashionsite', HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
import download_touch_skins as touch  # noqa: E402
from chardata.character_assets import (ATLAS_NAME, PAD, PIXELS_PER_UNIT,  # noqa: E402
                                       SHARED_NODE, SKIN_FORMAT, pack_atlas)

OWN = re.compile(r'^touch-(\d+)$')
WORN = re.compile(r'^(Chapeau|Cape|CapeBas|Bouclier|Arme)_\d$')
IDENTITY = (1, 0, 0, 1, 0, 0)
UNTINTED = np.eye(4, 5)
MIXES = {3: lambda under, over: under * over, 8: lambda under, over: np.minimum(under + over, 1)}
PAUSE = 1.5


def product(outer, inner):
    a, b, c, d, x, y = outer
    e, f, g, h, u, v = inner
    return (a * e + c * f, b * e + d * f, a * g + c * h, b * g + d * h,
            a * u + c * v + x, b * u + d * v + y)


def tint_of(child, placement):
    """The colours of one placed child as a 4 by 5 matrix: its filters, then its transform."""
    values = placement['colors'][child['colors'][0]]
    tint = np.hstack([np.diag(values[:4]), 255 * np.array(values[4:], float).reshape(4, 1)])
    for effect in (child.get('filters') or [[]])[0]:
        if effect['type'] == 'color matrix':
            tint = after(tint, np.reshape(effect['matrix'], (4, 5)))
    return tint


def after(outer, inner):
    return outer @ np.vstack([inner, (0, 0, 0, 0, 1)])


def shapes(placement, symbol_id, matrix=IDENTITY, tint=UNTINTED, mix=1):
    """(shape, matrix, tint, mix) of the first frame, back to front: the client lists the front first."""
    symbol = placement['symbols'].get(str(symbol_id))
    if symbol is None:
        return
    if symbol.get('isGraphic'):
        if symbol['w'] and symbol['h'] and symbol['sw'] and symbol['sh']:
            yield symbol, matrix, tint, mix
        return
    for child in reversed(symbol['children']):
        if child['frames'][0]:
            continue
        own = (child.get('blendModes') or [1])[0]
        yield from shapes(placement, child['id'],
                          product(matrix, placement['transforms'][child['transforms'][0]]),
                          after(tint, tint_of(child, placement)), own if own in MIXES else mix)


def tinted(image, tint):
    if np.array_equal(tint, UNTINTED):
        return image
    pixels = np.asarray(image).astype(float)
    changed = pixels @ tint[:, :4].T + tint[:, 4] * (pixels[..., 3:] > 0)
    return Image.fromarray(np.clip(np.rint(changed), 0, 255).astype(np.uint8), 'RGBA')


def laid(under, over, mix):
    """`over` on `under`, with the colours mixed where the game asks for it."""
    if mix in MIXES:
        below, above = (np.asarray(image).astype(float) / 255 for image in (under, over))
        shared = below[..., 3:]
        colours = (1 - shared) * above[..., :3] + shared * MIXES[mix](below[..., :3], above[..., :3])
        over = Image.fromarray(np.rint(255 * np.dstack([colours, above[..., 3:]])).astype(np.uint8), 'RGBA')
    return Image.alpha_composite(under, over)


def draw(placement, atlas, symbol_id):
    """(image, bounds) of a symbol in the preview's own units, or (None, None)."""
    found = list(shapes(placement, symbol_id))
    if not found:
        return None, None
    corners = np.array([(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])
                        for shape, m, _, _ in found
                        for x in (-shape['x'], shape['w'] - shape['x'])
                        for y in (-shape['y'], shape['h'] - shape['y'])])
    left, top = corners.min(axis=0)
    right, bottom = corners.max(axis=0)
    size = (math.ceil((right - left) * PIXELS_PER_UNIT) + PAD * 2,
            math.ceil((bottom - top) * PIXELS_PER_UNIT) + PAD * 2)
    screen = (PIXELS_PER_UNIT, 0, 0, PIXELS_PER_UNIT,
              PAD - left * PIXELS_PER_UNIT, PAD - top * PIXELS_PER_UNIT)
    out = Image.new('RGBA', size)
    for shape, matrix, tint, mix in found:
        box = (shape['sx'], shape['sy'], shape['sx'] + shape['sw'], shape['sy'] + shape['sh'])
        framed = Image.new('RGBA', (shape['sw'] + 2, shape['sh'] + 2))
        framed.paste(tinted(atlas.crop(box), tint), (1, 1))
        wide, high = shape['w'] / shape['sw'], shape['h'] / shape['sh']
        a, b, c, d, x, y = product(product(screen, matrix),
                                   (wide, 0, 0, high, -shape['x'] - wide, -shape['y'] - high))
        area = a * d - b * c
        if abs(area) < 1e-9:
            continue
        back = (d / area, -c / area, (c * y - d * x) / area, -b / area, a / area, (b * x - a * y) / area)
        layer = framed.convert('RGBa').transform(size, Image.Transform.AFFINE, back,
                                                 Image.Resampling.BICUBIC)
        out = laid(out, layer.convert('RGBA'), mix)
    bounds = {'x': round(float(left), 4), 'y': round(float(-top), 4), 'w': size[0], 'h': size[1],
              'ppu': PIXELS_PER_UNIT}
    return out, bounds


def write_skin(pieces, folder, emptied=()):
    """One skin the way the preview reads it, from its (image, bounds) by name and the
    nodes it leaves without a drawing, where nothing shows."""
    sheet, places = pack_atlas({name: image for name, (image, _) in pieces.items()})
    manifest = {name: dict(bounds, sx=places[name][0], sy=places[name][1])
                for name, (_, bounds) in pieces.items()}
    manifest.update((name, []) for name in emptied)
    os.makedirs(folder, exist_ok=True)
    sheet.save(os.path.join(folder, ATLAS_NAME), lossless=True, method=4)
    with open(os.path.join(folder, 'parts-v%d.json' % SKIN_FORMAT), 'w', encoding='utf-8') as handle:
        json.dump(manifest, handle)


def bake(placement, atlas, folder):
    """Write the worn pieces of one skin. Returns their names."""
    pieces, emptied = {}, []
    for symbol_id, symbol in placement['symbols'].items():
        name = symbol.get('className') or ''
        if SHARED_NODE.match(name) and not any(shapes(placement, symbol_id)):
            emptied.append(name)
        if not WORN.match(name):
            continue
        image, bounds = draw(placement, atlas, symbol_id)
        if image is not None and image.getbbox():
            pieces[name] = image, bounds
    if pieces:
        write_skin(pieces, folder, emptied)
    return sorted(pieces)


def own_skins(decisions):
    """The Touch numbers the pieces of the decision file wear."""
    named = (OWN.match(str(entry['skin'])) for entry in decisions.get('touch', {}).values())
    return sorted({int(found.group(1)) for found in named if found})


def placement_of(number, folder, assets_url):
    path = Path(folder) / ('%d.json' % number)
    if not path.exists():
        path.write_bytes(touch._get('%s/skins/%d.json' % (assets_url(), number)))
        time.sleep(PAUSE)
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skins', default=str(HERE / 'skins_touch'))
    parser.add_argument('--decisions', default=str(HERE / 'item_skins_by_version.json'))
    parser.add_argument('--out', default=str(ROOT / 'character_cache' / 'parts'))
    args = parser.parse_args()
    with open(args.decisions, encoding='utf-8') as handle:
        numbers = own_skins(json.load(handle))
    known = []

    def assets_url():
        if not known:
            known.append(touch.resolve_assets_url())
        return known[0]

    empty = []
    for number in numbers:
        placement = placement_of(number, args.skins, assets_url)
        atlas = Image.open(os.path.join(args.skins, '%d.png' % number)).convert('RGBA')
        if not bake(placement, atlas, os.path.join(args.out, 'touch-%d' % number)):
            empty.append(number)
    print('touch: %d own skins baked, nothing worn in %s' % (len(numbers) - len(empty), empty))
    return 1 if empty else 0


if __name__ == '__main__':
    sys.exit(main())
