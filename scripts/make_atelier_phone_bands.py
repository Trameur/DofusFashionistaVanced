# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Create tablet (_m.webp) and phone (_s.webp) header bands.

Usage: py scripts/make_atelier_phone_bands.py [--bands-dir DIR]
"""
import importlib.util
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
BANDS = os.path.join(HERE, '..', 'fashionsite', 'chardata', 'static', 'chardata', 'bands')
WORDMARKS = os.path.join(HERE, 'atelier_band_wordmarks')
WORDMARK_STYLE = {'dark': 'brakmar', 'light': 'bonta'}
WIDTH = 2212
QUALITY = 86
SCENE_END = 2040
SMALL_WIDTH = 1400
INK_BOX = (26, 24, 1338, 199)
INK_WIDTH = 610
MARGIN_RIGHT = 30
CENTER_Y = 0.66
REGISTRY = os.path.join(HERE, '..', 'fashionistapulp', 'fashionistapulp', 'game_versions.py')


def registry_versions():
    """Return version keys in page order, including staged versions."""
    spec = importlib.util.spec_from_file_location('band_game_versions', REGISTRY)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.version_keys(include_experimental=True)


def cut(band, theme):
    """Return the tablet and phone images in that order."""
    tablet = band.crop((band.width - WIDTH, 0, band.width, band.height))
    scene = band.crop((SCENE_END - SMALL_WIDTH, 0, SCENE_END, band.height))
    mark = Image.open(os.path.join(WORDMARKS, 'wordmark_%s.png' % WORDMARK_STYLE[theme])).convert('RGBA')
    scale = INK_WIDTH / float(INK_BOX[2] - INK_BOX[0])
    mark = mark.resize((round(mark.width * scale), round(mark.height * scale)), Image.LANCZOS)
    left = SMALL_WIDTH - MARGIN_RIGHT - round(INK_BOX[2] * scale)
    top = round(band.height * CENTER_Y - (INK_BOX[1] + INK_BOX[3]) * scale / 2)
    scene.paste(mark, (left, top), mark)
    return tablet, scene


def main(bands_dir):
    for version in registry_versions():
        for theme in ('dark', 'light'):
            name = 'band_%s_%s' % (version, theme)
            band = Image.open(os.path.join(bands_dir, name + '.webp')).convert('RGB')
            tablet, phone = cut(band, theme)
            tablet.save(os.path.join(bands_dir, name + '_m.webp'), 'WEBP', quality=QUALITY, method=6)
            phone.save(os.path.join(bands_dir, name + '_s.webp'), 'WEBP', quality=QUALITY, method=6)


if __name__ == '__main__':
    main(os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == '--bands-dir' else BANDS)

