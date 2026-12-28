# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Shareable PNG cards of a link-shared build, drawn once per build change and kept on disk."""

import hashlib
import io
import logging
import os
import re
import threading
import time
from functools import lru_cache

from django.conf import settings
from django.contrib.staticfiles import finders
from django.utils import translation
from PIL import Image, ImageDraw, ImageFont
from unidecode import unidecode


logger = logging.getLogger(__name__)

SIZES = {'mini': (344, 154), 'medium': (600, 315), 'large': (1200, 630)}
CARD_FORMAT = 1
SITE_HOST = 'dofusfashionista.gg'
SITE_NAME = 'The Dofus Fashionista'

MAX_CONCURRENT_RENDERS = 2
RENDER_WAIT_SECONDS = 8
RENDERS_PER_MINUTE = 30
MAX_BYTES = 1 << 30
CAP_CHECK_SECONDS = 300
BROKEN_SECONDS = 600

ELEMENTS = ('str', 'int', 'cha', 'agi')

# Atelier dark palette, modern-core.css
INK = {
    'bg': (22, 17, 10),
    'surface': (35, 27, 16),
    'surface_2': (44, 34, 21),
    'surface_3': (55, 43, 26),
    'text': (237, 229, 210),
    'head': (247, 238, 218),
    'muted': (185, 170, 136),
    'gold': (227, 191, 77),
    'frame': (201, 162, 74),
    'on_gold': (36, 26, 6),
}
ELEMENT_INK = {
    'str': (216, 168, 104),
    'int': (240, 138, 118),
    'cha': (124, 192, 240),
    'agi': (130, 204, 140),
}

_FONT_DIR = 'chardata/font/'
_FACES = {
    'regular': ('Barlow-Regular-latin.woff2', 'Barlow-Regular-ext.woff2'),
    'semibold': ('Barlow-SemiBold-latin.woff2', 'Barlow-SemiBold-ext.woff2'),
    'bold': ('Barlow-Bold-latin.woff2', 'Barlow-Bold-ext.woff2'),
    'num': ('BarlowSemiCondensed-Bold-num.woff2', 'Barlow-Bold-latin.woff2',
            'Barlow-Bold-ext.woff2'),
    'display': ('IMFellEnglishSC-Regular.woff2', 'Barlow-SemiBold-latin.woff2',
                'Barlow-SemiBold-ext.woff2'),
}
_ELLIPSIS = '\u2026'

_GEAR_ROW = (('Weapon', 0), ('Hat', 0), ('Cloak', 0), ('Amulet', 0), ('Ring', 0),
             ('Ring', 1), ('Belt', 0), ('Boots', 0), ('Shield', 0), ('Pet', 0))
_SECOND_ROW = ('Dofus', 'Emblem')
_ROW_LENGTH = 10


def _static_file(path):
    found = finders.find(path)
    if found:
        return found
    root = getattr(settings, 'STATIC_ROOT', None)
    if root:
        candidate = os.path.normpath(os.path.join(root, path))
        if candidate.startswith(os.path.normpath(root) + os.sep) and os.path.isfile(candidate):
            return candidate
    return None


@lru_cache(maxsize=96)
def _font(name, size):
    return ImageFont.truetype(_static_file(_FONT_DIR + name), size)


def _signature(font, ch):
    mask = font.getmask(ch)
    return mask.size, bytes(mask), font.getlength(ch)


@lru_cache(maxsize=8192)
def _covers(name, ch):
    font = _font(name, 32)
    return _signature(font, ch) != _signature(font, '\uffff')


def _runs(text, face):
    """The text cut into (font file, piece) runs, each glyph from the first file that has it."""
    names = _FACES[face]
    pieces = []
    for ch in text:
        name = next((n for n in names if _covers(n, ch)), None)
        if name is not None:
            pieces.append((name, ch))
            continue
        for sub in unidecode(ch):
            name = next((n for n in names if _covers(n, sub)), None)
            if name is not None:
                pieces.append((name, sub))
    runs = []
    for name, piece in pieces:
        if runs and runs[-1][0] == name:
            runs[-1] = (name, runs[-1][1] + piece)
        else:
            runs.append((name, piece))
    return runs


def drawable(text, face='regular'):
    """The text as the card will spell it: missing glyphs transliterated or dropped."""
    return ''.join(piece for _, piece in _runs(text or '', face))


def text_width(text, face, size):
    return sum(_font(name, size).getlength(piece) for name, piece in _runs(text, face))


def fit(text, face, size, width):
    """The text, shortened with an ellipsis when it is wider than width."""
    most = int(width / (size * 0.1)) + 2
    source = text or ''
    whole = drawable(source[:2 * most], face).strip()
    text = whole[:most]
    if len(source) <= 2 * most and len(whole) <= most and text_width(text, face, size) <= width:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if text_width(text[:middle].rstrip() + _ELLIPSIS, face, size) <= width:
            low = middle
        else:
            high = middle - 1
    text = text[:low].rstrip()
    return text + _ELLIPSIS if text else ''


def draw_text(draw, x, baseline, text, face, size, fill, anchor='left'):
    """Draw on a baseline; returns the x after the text."""
    width = text_width(text, face, size)
    if anchor == 'right':
        x -= width
    elif anchor == 'center':
        x -= width / 2
    for name, piece in _runs(text, face):
        font = _font(name, size)
        draw.text((x, baseline), piece, font=font, fill=fill, anchor='ls')
        x += font.getlength(piece)
    return x


@lru_cache(maxsize=512)
def _picture(path, size):
    """A static picture fitted in a size x size square, or None."""
    full = _static_file(path)
    if not full:
        return None
    try:
        with Image.open(full) as source:
            picture = source.convert('RGBA')
    except Exception:
        logger.warning('card picture %s cannot be read', path, exc_info=True)
        return None
    picture.thumbnail((size, size), Image.LANCZOS)
    square = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    square.paste(picture, ((size - picture.width) // 2, (size - picture.height) // 2))
    return square


def _paste(card, path, x, y, size):
    picture = _picture(path, size) if path else None
    if picture is not None:
        card.alpha_composite(picture, (int(x), int(y)))
    return picture is not None


def number(value):
    """Digits grouped by thin spaces, the same in every language."""
    value = int(round(value or 0))
    sign = '-' if value < 0 else ''
    digits = str(abs(value))
    groups = []
    while len(digits) > 3:
        groups.insert(0, digits[-3:])
        digits = digits[:-3]
    groups.insert(0, digits)
    return sign + '\u202f'.join(groups)


# Facts

def build_elements(char_build):
    """The elements the build names, in its own order."""
    from chardata.smart_build import ASPECT_TO_SHORT_NAME
    keys = {short.lower(): key for key, short in ASPECT_TO_SHORT_NAME.items()}
    found = []
    for token in (char_build or '').replace('/', ' ').split():
        key = keys.get(token.lower())
        if key == 'omni':
            return list(ELEMENTS)
        if key in ELEMENTS and key not in found:
            found.append(key)
    return found


def _item_picture(item, game_version):
    from chardata.image_store import RETRO_PLACEHOLDER, get_image_url
    path = get_image_url(item.type, item.name, game_version,
                         picture=getattr(item, 'picture', None))
    if not path or path == RETRO_PLACEHOLDER:
        return None
    large = path.replace('/60x60/', '/').replace('-60-60.png', '.png')
    if large != path and _static_file(large):
        return large
    return path


def _slots(solution, game_version):
    """Two rows of item pictures: the gear, then the Dofus and emblems."""
    items = getattr(solution, 'items', None) or {}

    def worn(slot):
        return [item for item in items.get(slot, []) if getattr(item, 'item_added', False)]

    gear = []
    for slot, index in _GEAR_ROW:
        pieces = worn(slot)
        gear.append(_item_picture(pieces[index], game_version) if index < len(pieces) else None)
    second = []
    for slot in _SECOND_ROW:
        second.extend(_item_picture(item, game_version) for item in worn(slot))
    return gear, second[:_ROW_LENGTH]


def _stat(key, total, structure, game_version):
    from chardata.stat_icons import get_stat_icon_path
    from chardata.translation_util import localized_stat_name
    stat = structure.get_stat_by_key(key)
    name = localized_stat_name(stat.name, game_version) if stat is not None else key
    return {'key': key, 'label': str(name), 'value': total.get(key) or 0,
            'icon': get_stat_icon_path(key)}


def version_name(game_version):
    from fashionistapulp.game_versions import get_game_version
    label = str(get_game_version(game_version or 'dofus3').label)
    if label == 'Beta':
        return 'Dofus 3 Beta'
    return label if label.startswith(('Dofus', 'Wakfu')) else 'Dofus ' + label


def _shown_author(alias):
    from chardata.public_name import looks_like_an_address
    alias = (alias or '').strip()
    if not alias or looks_like_an_address(alias):
        return ''
    return alias


def card_facts(char, solution, game_version, best_turn=None, author='', supporter=False, at_least=False):
    """Everything a card shows, in the active language."""
    from django.utils.translation import gettext as _
    from chardata.build_name import display_name
    from chardata.presets import ELEMENT_DAMAGE
    from chardata.solution_view import class_avatar_path
    from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
    from fashionistapulp.structure import get_structure

    structure = get_structure(game_version)
    total = solution.get_stats_total() if solution is not None else {}
    elements = build_elements(char.char_build)
    main = elements[0] if elements else max(ELEMENTS, key=lambda key: total.get(key) or 0)
    used = set(structure.get_used_stat_keys())
    damage_key = ELEMENT_DAMAGE[main] if ELEMENT_DAMAGE[main] in used else 'dam'

    def stat(key):
        return _stat(key, total, structure, game_version)

    name = (char.char_name or '').strip() or display_name(char)
    gear, second = _slots(solution, game_version)
    return {
        'name': name,
        'class_name': str(LOCALIZED_CHARACTER_CLASSES.get(char.char_class, char.char_class or '')),
        'level_line': '%s %s' % (_('lvl'), char.level),
        'version': version_name(char.game_version),
        'avatar': class_avatar_path(char),
        'elements': [{'key': key, 'label': stat(key)['label']} for key in elements],
        'best_turn': best_turn,
        'best_turn_at_least': at_least,
        'best_turn_label': _('Best turn'),
        'gear': gear,
        'second': second,
        'core': [stat(key) for key in ('ap', 'mp', 'range', 'hp')],
        'characteristics': [stat(key) for key in (elements or [main])],
        'main': stat(main),
        'damage': stat(damage_key),
        'resists': [stat(key) for key in ('neutresper', 'earthresper', 'fireresper',
                                          'waterresper', 'airresper') if key in used],
        'author': _shown_author(author),
        'by': _('by'),
        'supporter': bool(supporter) and bool(_shown_author(author)),
        'supporter_label': _('Supporter'),
    }


# Drawing

def _frame(card, width, height, radius):
    draw = ImageDraw.Draw(card)
    top, bottom = INK['surface'], INK['bg']
    for y in range(height):
        share = y / max(1, height - 1)
        draw.line([(0, y), (width, y)], fill=tuple(
            int(top[i] + (bottom[i] - top[i]) * share) for i in range(3)) + (255,))
    draw.rounded_rectangle([1, 1, width - 2, height - 2], radius=radius,
                           outline=INK['frame'], width=2)
    return draw


def _chip(draw, x, baseline, text, color, size):
    """An element pill; returns the x after it."""
    width = text_width(text, 'semibold', size)
    pad = size * 0.55
    height = size * 1.45
    top = baseline - size * 1.05
    tint = tuple(int(c * 0.22 + INK['surface'][i] * 0.78) for i, c in enumerate(color))
    draw.rounded_rectangle([x, top, x + width + 2 * pad, top + height], radius=height / 2,
                           fill=tint, outline=color, width=1)
    draw_text(draw, x + pad, baseline, text, 'semibold', size, color)
    return x + width + 2 * pad


def _elements(draw, x, baseline, facts, size, room):
    for element in facts['elements']:
        if x + text_width(element['label'], 'semibold', size) + size * 1.2 > room:
            break
        x = _chip(draw, x, baseline, element['label'], ELEMENT_INK[element['key']], size) + size * 0.4
    return x


def _slot_box(card, draw, x, y, size, path):
    draw.rounded_rectangle([x, y, x + size, y + size], radius=max(4, size // 7),
                           fill=INK['surface_3'], outline=(90, 72, 36), width=1)
    inner = size - 2 if size < 40 else int(size * 0.86)
    offset = (size - inner) // 2
    _paste(card, path, x + offset, y + offset, inner)


def _item_rows(card, draw, facts, x, y, size, gap, row_gap):
    for row, paths in enumerate((facts['gear'], facts['second'])):
        for index, path in enumerate(paths):
            _slot_box(card, draw, x + index * (size + gap), y + row * (size + row_gap), size, path)


def _stat_tiles(card, draw, stats, x, y, width, height, gap, value_size, label_size, icon_size):
    count = len(stats)
    if not count:
        return
    tile = (width - gap * (count - 1)) / count
    for index, stat in enumerate(stats):
        left = x + index * (tile + gap)
        draw.rounded_rectangle([left, y, left + tile, y + height], radius=min(8, height // 4),
                               fill=INK['surface_2'], outline=(74, 58, 32), width=1)
        value = number(stat['value'])
        if stat['key'].endswith('resper'):
            value += '%'
        icon_y = y + (height - icon_size) / 2 - label_size * 0.55
        pad = max(5, tile * 0.08)
        _paste(card, stat['icon'], left + pad, icon_y, icon_size)
        size = value_size
        while size > 10 and text_width(value, 'num', size) > tile - 2 * pad - icon_size - 4:
            size -= 1
        baseline = y + height / 2 + value_size * (0.1 if label_size else 0.36)
        draw_text(draw, left + tile - pad, baseline, value, 'num', size, INK['head'], anchor='right')
        if not label_size:
            continue
        label = fit(stat['label'], 'regular', label_size, tile - 10)
        draw_text(draw, left + tile / 2, y + height - label_size * 0.55, label,
                  'regular', label_size, INK['muted'], anchor='center')


def _avatar(card, draw, facts, x, y, size):
    draw.rounded_rectangle([x, y, x + size, y + size], radius=max(8, size // 9),
                           fill=INK['surface_2'], outline=INK['frame'], width=2)
    inset = max(3, size // 24)
    _paste(card, facts['avatar'], x + inset, y + inset, size - 2 * inset)


def _meta_line(facts, with_version=False):
    parts = [facts['class_name'], facts['level_line']]
    if with_version:
        parts.append(facts['version'])
    return ' \u00b7 '.join(part for part in parts if part)


def _turn_text(facts):
    return number(facts['best_turn']) + ('+' if facts.get('best_turn_at_least') else '')


def _best_turn(draw, x, label_baseline, value_baseline, facts, label_size, value_size, anchor):
    if not facts['best_turn']:
        return
    draw_text(draw, x, label_baseline, facts['best_turn_label'], 'semibold', label_size,
              INK['muted'], anchor=anchor)
    draw_text(draw, x, value_baseline, _turn_text(facts), 'num', value_size,
              INK['gold'], anchor=anchor)


def _supporter_pill(draw, x, baseline, facts, size):
    label = facts['supporter_label']
    width = text_width(label, 'bold', size)
    pad = size * 0.6
    top = baseline - size * 1.05
    draw.rounded_rectangle([x, top, x + width + 2 * pad, top + size * 1.45],
                           radius=size * 0.72, fill=(58, 45, 14), outline=INK['gold'], width=1)
    draw_text(draw, x + pad, baseline, label, 'bold', size, INK['gold'])


def mini_rows(count):
    """Items per row on the mini: two rows as even as they go, the first never the shorter."""
    first = (count + 1) // 2
    return [first, count - first] if count > 1 else [count]


def _mini_items(card, draw, paths, x, y, width, row_gap):
    rows = mini_rows(len(paths))
    widest = max(rows) if rows else 0
    if not widest:
        return y
    slot = min(29, int((width - 3 * (widest - 1)) // widest))
    gap = (width - widest * slot) / (widest - 1) if widest > 1 else 0
    start = 0
    for row, count in enumerate(rows):
        for index, path in enumerate(paths[start:start + count]):
            _slot_box(card, draw, int(round(x + index * (slot + gap))),
                      y + row * (slot + row_gap), slot, path)
        start += count
    return y + len(rows) * slot + (len(rows) - 1) * row_gap


def _mini_stats(card, draw, stats, x, y, width, height, gap):
    """One strip of icon and number tiles, each as wide as its number needs, the spare shared out."""
    icon, pad, value_size = 14, 5, 15
    values = [number(stat['value']) for stat in stats]
    while value_size > 14 and (sum(text_width(v, 'num', value_size) for v in values)
                               + len(stats) * (icon + 2 * pad + 4) + gap * (len(stats) - 1)) > width:
        value_size -= 1
    natural = [text_width(v, 'num', value_size) + icon + 2 * pad + 4 for v in values]
    spare = (width - sum(natural) - gap * (len(stats) - 1)) / max(1, len(stats))
    left = x
    for stat, value, room in zip(stats, values, natural):
        tile = room + spare
        draw.rounded_rectangle([left, y, left + tile, y + height], radius=6,
                               fill=INK['surface_2'], outline=(74, 58, 32), width=1)
        _paste(card, stat['icon'], left + pad, y + (height - icon) / 2, icon)
        draw_text(draw, left + tile - pad, y + height / 2 + value_size * 0.36, value,
                  'num', value_size, INK['head'], anchor='right')
        left += tile + gap


def draw_mini(facts):
    width, height = SIZES['mini']
    card = Image.new('RGBA', (width, height))
    draw = _frame(card, width, height, 9)
    _avatar(card, draw, facts, 6, 6, 66)
    left, right = 78, width - 6
    draw_text(draw, left, 21, fit(facts['name'], 'semibold', 17, right - left),
              'semibold', 17, INK['head'])
    pills = sum(text_width(e['label'], 'semibold', 11) + 16 for e in facts['elements'])
    meta = _meta_line(facts, with_version=True)
    if text_width(meta, 'regular', 12) + 6 + pills > right - left:
        meta = _meta_line(facts)
    meta = fit(meta, 'regular', 12, right - left)
    after = draw_text(draw, left, 37, meta, 'regular', 12, INK['muted'])
    _elements(draw, after + 6, 37, facts, 11, right)
    bottom = _mini_items(card, draw, list(facts['gear']) + list(facts['second']),
                         left, 43, right - left, 3)
    if facts['best_turn']:
        column = 66
        draw_text(draw, 39, 88, fit(facts['best_turn_label'], 'semibold', 11, column),
                  'semibold', 11, INK['muted'], anchor='center')
        draw_text(draw, 39, 106, _turn_text(facts), 'num', 20, INK['gold'],
                  anchor='center')
    strip = max(bottom, 72) + 5
    stats = facts['core'] + [facts['main'], facts['damage']]
    _mini_stats(card, draw, stats, 6, strip, width - 12, 24, 3)
    draw_text(draw, 8, strip + 39, SITE_NAME, 'display', 13, INK['gold'])
    draw_text(draw, right - 2, strip + 38, SITE_HOST, 'regular', 11, INK['muted'], anchor='right')
    return card


def draw_medium(facts):
    width, height = SIZES['medium']
    card = Image.new('RGBA', (width, height))
    draw = _frame(card, width, height, 12)
    _avatar(card, draw, facts, 14, 12, 80)
    left, right = 108, width - 16
    turn_room = 0
    if facts['best_turn']:
        turn_room = max(text_width(_turn_text(facts), 'num', 32),
                        text_width(facts['best_turn_label'], 'semibold', 12)) + 18
    draw_text(draw, left, 42, fit(facts['name'], 'semibold', 25, right - left - turn_room),
              'semibold', 25, INK['head'])
    meta = fit(_meta_line(facts, with_version=True), 'regular', 15, right - left - turn_room)
    after = draw_text(draw, left, 68, meta, 'regular', 15, INK['muted'])
    _elements(draw, after + 10, 68, facts, 12, right - turn_room)
    _best_turn(draw, right, 36, 72, facts, 12, 32, 'right')
    draw.line([(16, 104), (width - 16, 104)], fill=(90, 72, 36), width=1)
    size, gap = 46, 8
    row = _ROW_LENGTH * size + (_ROW_LENGTH - 1) * gap
    _item_rows(card, draw, facts, (width - row) // 2, 116, size, gap, 8)
    stats = facts['core'] + [facts['main'], facts['damage']]
    _stat_tiles(card, draw, stats, 16, 228, width - 32, 50, 7, 19, 11, 18)
    draw_text(draw, 18, 302, SITE_HOST, 'regular', 13, INK['muted'])
    draw_text(draw, width - 18, 303, SITE_NAME, 'display', 19, INK['gold'], anchor='right')
    return card


def draw_large(facts):
    width, height = SIZES['large']
    card = Image.new('RGBA', (width, height))
    draw = _frame(card, width, height, 18)
    _avatar(card, draw, facts, 34, 40, 300)
    _best_turn(draw, 184, 402, 466, facts, 21, 62, 'center')
    left, right = 364, width - 36
    draw_text(draw, left, 88, fit(facts['name'], 'semibold', 46, right - left),
              'semibold', 46, INK['head'])
    meta = fit(_meta_line(facts, with_version=True), 'regular', 23, right - left - 160)
    after = draw_text(draw, left, 128, meta, 'regular', 23, INK['muted'])
    _elements(draw, after + 14, 128, facts, 17, right)
    if facts['author']:
        by = '%s ' % facts['by']
        x = draw_text(draw, left, 166, by, 'regular', 20, INK['muted'])
        name = fit(facts['author'], 'semibold', 20, right - x - 160)
        x = draw_text(draw, x, 166, name, 'semibold', 20, INK['text'])
        if facts['supporter']:
            _supporter_pill(draw, x + 12, 166, facts, 14)
    size, gap = 66, 10
    _item_rows(card, draw, facts, left, 194, size, gap, 12)
    stats = facts['core'] + facts['characteristics'] + [facts['damage']]
    _stat_tiles(card, draw, stats[:9], left, 366, right - left, 70, 8, 27, 14, 24)
    _stat_tiles(card, draw, facts['resists'], left, 448, right - left, 70, 8, 27, 14, 24)
    draw.line([(34, 548), (width - 34, 548)], fill=(90, 72, 36), width=1)
    draw_text(draw, 36, 594, SITE_HOST, 'regular', 24, INK['muted'])
    draw_text(draw, width - 36, 598, SITE_NAME, 'display', 38, INK['gold'], anchor='right')
    return card


_DRAWERS = {'mini': draw_mini, 'medium': draw_medium, 'large': draw_large}


def render(facts, size):
    card = facts.get('drawers', _DRAWERS)[size](facts).convert('RGB')
    out = io.BytesIO()
    card.save(out, format='PNG', optimize=True)
    return out.getvalue()


# Disk cache

def card_dir():
    configured = getattr(settings, 'BUILD_CARD_DIR', None)
    if configured:
        return configured
    from chardata.character_assets import cache_dir
    return os.path.join(cache_dir(), 'cards')


def _canonical(value):
    if isinstance(value, dict):
        return sorted((str(key), _canonical(item)) for key, item in value.items())
    if isinstance(value, (list, tuple, set)):
        return [_canonical(item) for item in value]
    return str(value)


# The code and every table it ships beside it: a figure read from a table changes when the table does
CODE_AND_TABLES = ('.py', '.json')


def stamp_files(digest, roots):
    """Feeds digest the name and content of the files under each (root, suffixes), tests left out."""
    for root, suffixes in roots:
        for folder, folders, names in os.walk(root):
            folders[:] = sorted(name for name in folders
                                if name not in ('__pycache__', 'migrations'))
            for name in sorted(names):
                if name.endswith(suffixes) and not name.startswith('tests'):
                    digest.update(name.encode('utf-8'))
                    with open(os.path.join(folder, name), 'rb') as handle:
                        digest.update(handle.read())


def stamped_roots():
    """[(folder, suffixes)] the code stamp reads."""
    here = os.path.dirname(os.path.abspath(__file__))
    from fashionistapulp import structure
    return [(here, CODE_AND_TABLES), (os.path.dirname(os.path.abspath(structure.__file__)), CODE_AND_TABLES),
            (os.path.join(os.path.dirname(here), 'locale'), ('.mo',))]


@lru_cache(maxsize=1)
def code_stamp():
    """A digest of the deployed code, its tables, translations and static manifest."""
    digest = hashlib.sha1()
    stamp_files(digest, stamped_roots())
    manifest = os.path.join(getattr(settings, 'STATIC_ROOT', None) or '', 'staticfiles.json')
    if os.path.isfile(manifest):
        with open(manifest, 'rb') as handle:
            digest.update(handle.read())
    return digest.hexdigest()


def _roll_overrides(char):
    from chardata.inventory_solver import get_effective_stat_overrides
    return repr(_canonical(get_effective_stat_overrides(char)))


def card_token(char, author='', supporter=False):
    """Changes whenever anything the card shows may have changed."""
    from chardata.data_versions import current_data_version
    stamp = char.modified_time.timestamp() if char.modified_time else 0
    data_version = current_data_version(char.game_version or 'dofus3')
    parts = '%d|%d|%s|%s|%s|%s|%s|%s|%d' % (
        char.pk, int(stamp * 1000000), author or '', int(bool(supporter)), data_version,
        code_stamp(), _roll_overrides(char), char.weapon_forge or '', CARD_FORMAT)
    return hashlib.sha1(parts.encode('utf-8')).hexdigest()[:12]


def card_path(char, size, language, token):
    return os.path.join(card_dir(), str(char.pk), '%s-%s-%s.png' % (token, size, language))


_CARD_NAME = r'[0-9a-f]{12}-(?:%s)-[a-z]{2}\.png' % '|'.join(SIZES)
_CARD_FILE = re.compile(_CARD_NAME, re.ASCII)
_CARD_TEMP = re.compile(_CARD_NAME + r'\.[0-9]+\.[0-9]+\.tmp', re.ASCII)
_BUILD_FOLDER = re.compile(r'[0-9]+', re.ASCII)
UNREAD_DAYS = 90


def _a_card(name):
    return bool(_CARD_FILE.fullmatch(name) or _CARD_TEMP.fullmatch(name))


def _prune_siblings(path, token):
    folder = os.path.dirname(path)
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        if _CARD_FILE.fullmatch(name) and not name.startswith(token + '-'):
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass


def store(path, data, token):
    """Write the card file; False when the disk refused it."""
    temporary = '%s.%d.%d.tmp' % (path, os.getpid(), threading.get_ident())
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(temporary, 'wb') as handle:
            handle.write(data)
        os.replace(temporary, path)
    except OSError:
        logger.warning('card %s could not be stored', path, exc_info=True)
        try:
            os.remove(temporary)
        except OSError:
            pass
        return False
    _prune_siblings(path, token)
    try:
        enforce_cap(if_due=True)
    except OSError:
        logger.warning('card folder cap check failed', exc_info=True)
    return True


def mark_read(path, now=None):
    """Move the file's time forward, at most once a day."""
    now = now if now is not None else time.time()
    try:
        if os.stat(path).st_mtime < now - 86400:
            os.utime(path, (now, now))
    except OSError:
        pass


def _card_files(root):
    """(path, size, last read) of every card file in the build folders under root."""
    found = []
    with os.scandir(root) as folders:
        for folder in folders:
            if not _BUILD_FOLDER.fullmatch(folder.name) or not folder.is_dir(follow_symlinks=False):
                continue
            with os.scandir(folder.path) as files:
                for entry in files:
                    if not _a_card(entry.name) or not entry.is_file(follow_symlinks=False):
                        continue
                    seen = entry.stat(follow_symlinks=False)
                    found.append((entry.path, seen.st_size, max(seen.st_atime, seen.st_mtime)))
    return found


def _card_root():
    root = os.path.realpath(card_dir())
    if not os.path.isdir(root) or os.path.dirname(root) == root:
        return None
    return root


def stale_cards(days=UNREAD_DAYS, now=None):
    """Card files neither read nor written for `days`: only card names, only in build folders of card_dir()."""
    root = _card_root()
    if root is None:
        return []
    cutoff = (now if now is not None else time.time()) - days * 86400
    return [path for path, _, seen in _card_files(root) if seen < cutoff]


def enforce_cap(limit=None, *, if_due=False):
    """The marker's modification time records the last successful check across workers."""
    from chardata.solver_slots import _try_lock

    root = _card_root()
    if root is None:
        return 0
    descriptor = os.open(os.path.join(root, '.cap-check'), os.O_RDWR | os.O_CREAT, 0o600)
    with os.fdopen(descriptor, 'r+b') as marker:
        if not _try_lock(descriptor):
            return 0
        checked = os.fstat(descriptor)
        if if_due and checked.st_size and 0 <= time.time() - checked.st_mtime < CAP_CHECK_SECONDS:
            return 0
        removed = _trim_cards(root, limit)
        marker.write(b'1')
        return removed


def _trim_cards(root, limit):
    """Delete the longest unread cards until the folder is back under 90% of its cap."""
    limit = limit if limit is not None else getattr(settings, 'BUILD_CARD_MAX_BYTES', MAX_BYTES)
    files = _card_files(root)
    total = sum(size for _, size, _ in files)
    if total <= limit:
        return 0
    doomed = []
    for path, size, _ in sorted(files, key=lambda found: found[2]):
        if total <= limit * 0.9:
            break
        doomed.append(path)
        total -= size
    return remove_cards(doomed)


def remove_cards(paths):
    """Delete these card files, then their build folders left empty; returns how many files went."""
    root = os.path.realpath(card_dir())
    removed = 0
    folders = set()
    for path in paths:
        real = os.path.realpath(path)
        if (os.path.dirname(os.path.dirname(real)) != root
                or not _a_card(os.path.basename(real))
                or not _BUILD_FOLDER.fullmatch(os.path.basename(os.path.dirname(real)))):
            continue
        try:
            os.remove(real)
        except OSError:
            continue
        removed += 1
        folders.add(os.path.dirname(real))
    for folder in folders:
        try:
            os.rmdir(folder)
        except OSError:
            pass
    return removed


def forget_cards(char_ids):
    root = _card_root()
    if root is None:
        return 0
    paths = []
    for char_id in char_ids:
        folder = os.path.join(root, str(int(char_id)))
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        paths.extend(os.path.join(folder, name) for name in names)
    return remove_cards(paths)


class Busy(Exception):
    """No render slot came free in time, or the minute's budget is spent."""


_slots_free = threading.BoundedSemaphore(MAX_CONCURRENT_RENDERS)
_budget_lock = threading.Lock()
_budget = {'minute': None, 'count': 0}


def _spend_budget():
    minute = int(time.time() // 60)
    with _budget_lock:
        if _budget['minute'] != minute:
            _budget['minute'] = minute
            _budget['count'] = 0
        if _budget['count'] >= RENDERS_PER_MINUTE:
            return False
        _budget['count'] += 1
        return True


def render_bounded(make_facts, size, language):
    """Render under the concurrency cap and the per-minute budget, or raise Busy."""
    if not _slots_free.acquire(timeout=RENDER_WAIT_SECONDS):
        raise Busy()
    try:
        if not _spend_budget():
            raise Busy()
        with translation.override(language):
            return render(make_facts(), size)
    finally:
        _slots_free.release()
