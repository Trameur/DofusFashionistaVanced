# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The PNG card of a Wakfu build: its facts and its three drawings, on the frame of the Dofus one."""

import contextlib
import logging
from functools import lru_cache

from PIL import Image, ImageOps

from chardata import build_card as base
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_page_turn as page_turn

logger = logging.getLogger(__name__)

MASTERIES_SHOWN = 5
CORE = ('hp', 'ap', 'mp', 'wp', 'range')
EDGE = (90, 72, 36)
TILE_EDGE = (74, 58, 32)
ELEMENT_INK = {'fire': base.ELEMENT_INK['int'], 'water': base.ELEMENT_INK['cha'],
               'earth': base.ELEMENT_INK['agi'], 'air': (205, 166, 242)}
ELEMENT_PICTURES = {'fire': 1, 'water': 2, 'earth': 3, 'air': 4}


# Facts

def _element_picture(element):
    return 'chardata/elements/wakfu/%d.webp' % ELEMENT_PICTURES[element]


def _item(piece):
    from chardata.image_store import RETRO_PLACEHOLDER, get_image_url
    path = get_image_url('', piece.name, game_version=data.GAME_VERSION, picture=piece.gfx)
    return {'picture': None if path == RETRO_PLACEHOLDER else path, 'rarity': piece.rarity}


def _items(page):
    """One entry per slot, None for an empty one; the hand a two-handed weapon takes is left out."""
    from fashionistapulp.wakfu_slots import (BLOCKED_BY_TWO_HANDED, SOLVED_SLOTS, TWO_HANDED_FLAG)
    worn = page.solution.item_per_slot
    weapon = page.structure.get_item_by_id(worn.get('FIRST_WEAPON'))
    taken = weapon is not None and TWO_HANDED_FLAG in (weapon.flags or ())
    return [_item(page.pieces[worn[slot]]) if worn.get(slot) in page.pieces else None
            for slot in SOLVED_SLOTS if not (taken and slot == BLOCKED_BY_TWO_HANDED)]


def _element_of(key):
    return key.split('_')[1]


def _masteries(page):
    """The best element mastery of the build, then its other masteries, the highest first."""
    from chardata.wakfu_solution_page import ELEMENT_MASTERIES, MASTERIES

    def stat(key):
        return {'key': key, 'label': page.label(key)[0].strip('% '),
                'value': page.number(key, True),
                'icon': _element_picture(_element_of(key)) if key in ELEMENT_MASTERIES else None}
    asked = ['dmg_%s_percent' % name for name in page.solution.elements]
    first = max((stat(key) for key in asked or ELEMENT_MASTERIES), key=lambda one: one['value'])
    others = sorted((stat(key) for key in MASTERIES if key not in ELEMENT_MASTERIES),
                    key=lambda one: -one['value'])
    return ([first] + [one for one in others if one['value'] > 0])[:MASTERIES_SHOWN]


def _turn(solution):
    """(what the figure tells, in one word, the figure) of the turn the page of the build shows."""
    from django.utils.translation import gettext as _
    found = page_turn.turn_of_set(solution)
    if (found is None or not found.turn.casts
            or not page_turn.comes_first(solution.preset)):
        return '', '', None
    if page_turn.shows_damage(solution.preset):
        return _('Best turn'), _('Best turn'), page_turn.whole(found) or None
    if solution.preset in page_turn.GOAL_OF_PRESET:
        short = {page_turn.DAMAGE: _('Damage'), page_turn.HEAL: _('Heals')}
        return (str(page_turn.GOALS[found.goal]), short.get(found.goal, _('Armor')),
                page_turn.whole(found) or None)
    return '', '', None


def card_facts(char, stored, author='', supporter=False):
    """Everything a card shows, in the active language."""
    from django.utils.translation import gettext as _
    from chardata.wakfu_builds import class_id, display_name
    from chardata.wakfu_enchant import edited_solution
    from chardata.wakfu_solution_page import ELEMENTS, _Page
    from fashionistapulp.structure import get_structure
    from fashionistapulp.translation import get_supported_language
    structure = get_structure(data.GAME_VERSION)
    solution = edited_solution(structure, char, stored)
    with contextlib.closing(data.connect()) as conn:
        page = _Page(conn, structure, solution, get_supported_language())
        turn_label, turn_word, turn = _turn(solution)
        masteries = _masteries(page)
        elements = sorted(solution.elements, key=lambda name: name != _element_of(masteries[0]['key']))
        return {
            'name': (char.char_name or '').strip() or display_name(char),
            'class_name': page.source.breed_name(solution.class_id) or '',
            'level_line': '%s %s' % (_('lvl'), solution.level),
            'version': base.version_name(char.game_version),
            'avatar': 'chardata/classes/wakfu/portrait80/%d.webp' % (
                (solution.class_id or class_id(char.char_class)) * 10),
            'elements': [{'key': name, 'label': str(ELEMENTS[name])}
                         for name in elements],
            'best_turn': turn, 'best_turn_label': turn_label,
            'best_turn_word': turn_word,
            'items': _items(page),
            'core': [{'key': key, 'label': page.label(key)[0], 'value': page.number(key, True),
                      'icon': None} for key in CORE],
            'masteries': masteries,
            'resists': [{'key': row['key'], 'label': str(ELEMENTS[_element_of(row['key'])]),
                         'value': row['fight'], 'percent': row['fight_percent'],
                         'icon': _element_picture(_element_of(row['key']))}
                        for row in page.resistances()],
            'author': base._shown_author(author), 'by': _('by'),
            'supporter': bool(supporter) and bool(base._shown_author(author)),
            'supporter_label': _('Supporter'),
            'drawers': DRAWERS,
        }


# Drawing

@lru_cache(maxsize=512)
def _scaled(path, size):
    """A static picture brought to size x size, larger or smaller than it is, or None."""
    full = base._static_file(path)
    if not full:
        return None
    try:
        with Image.open(full) as source:
            return ImageOps.pad(source.convert('RGBA'), (size, size), Image.LANCZOS)
    except Exception:
        logger.warning('card picture %s cannot be read', path, exc_info=True)
        return None


def _paste(card, path, x, y, size):
    picture = _scaled(path, int(size)) if path else None
    if picture is not None:
        card.alpha_composite(picture, (int(x), int(y)))


@lru_cache(maxsize=16)
def rarity_ink(rarity):
    """The colour of the frame the game draws around an item of that rarity."""
    path = 'chardata/rarity/wakfu/%s.webp' % rarity
    full = base._static_file(path) if rarity is not None else None
    if not full:
        return EDGE
    with Image.open(full) as source:
        frame = source.convert('RGBA')
    pixels = [frame.getpixel((frame.width // 2, y)) for y in range(4)]
    solid = [one[:3] for one in pixels if one[3] > 200]
    return max(solid, key=sum) if solid else EDGE


def _slot(card, draw, x, y, size, item):
    draw.rounded_rectangle([x, y, x + size, y + size], radius=max(4, size // 7),
                           fill=base.INK['surface_3'],
                           outline=rarity_ink(item['rarity']) if item else EDGE,
                           width=2 if item and size > 40 else 1)
    if item and item['picture']:
        inner = size - 4 if size < 40 else int(size * 0.84)
        _paste(card, item['picture'], x + (size - inner + 1) // 2, y + (size - inner + 1) // 2,
               inner)


def _rows(card, draw, items, x, y, size, gap, row_gap):
    start = 0
    for row, count in enumerate(base.mini_rows(len(items))):
        for index, item in enumerate(items[start:start + count]):
            _slot(card, draw, int(round(x + index * (size + gap))), y + row * (size + row_gap),
                  size, item)
        start += count


def _portrait(card, draw, facts, x, y, size):
    draw.rounded_rectangle([x, y, x + size, y + size], radius=max(8, size // 9),
                           fill=base.INK['surface_2'], outline=base.INK['frame'], width=2)
    inset = max(3, size // 24)
    _paste(card, facts['avatar'], x + inset, y + inset, size - 2 * inset)


def _tile(draw, x, y, width, height):
    draw.rounded_rectangle([x, y, x + width, y + height], radius=min(8, height // 4),
                           fill=base.INK['surface_2'], outline=TILE_EDGE, width=1)


def _shrunk(text, face, size, least, room):
    while size > least and base.text_width(text, face, size) > room:
        size -= 1
    return size


def _tiles(card, draw, stats, x, y, width, height, gap, value_size, label_size, narrow=None):
    """A value over its name in each tile, the element picture before the value. narrow: the
    width of the tiles of the first characteristics, the masteries sharing the rest."""
    even = (width - gap * (len(stats) - 1)) / max(1, len(stats))
    masteries = max(1, sum(one['key'] not in CORE for one in stats))
    wide_tile = even + (even - narrow) * (len(stats) - masteries) / masteries if narrow else even
    right = x
    for stat in stats:
        left, tile = right, narrow if narrow and stat['key'] in CORE else wide_tile
        right = left + tile + gap
        _tile(draw, left, y, tile, height)
        value = base.number(stat['value'])
        icon = value_size if stat['icon'] else 0
        size = _shrunk(value, 'num', value_size, 10, tile - 12 - icon)
        wide = base.text_width(value, 'num', size) + (icon + 5 if icon else 0)
        start = left + (tile - wide) / 2
        baseline = y + height * 0.5
        if icon:
            _paste(card, stat['icon'], start, baseline - icon * 0.86, icon)
            start += icon + 5
        base.draw_text(draw, start, baseline, value, 'num', size, base.INK['head'])
        small = _shrunk(stat['label'], 'regular', label_size, label_size - 2, tile - 8)
        base.draw_text(draw, left + tile / 2, y + height - label_size * 0.62,
                       base.fit(stat['label'], 'regular', small, tile - 8), 'regular', small,
                       base.INK['muted'], anchor='center')


def _resists(card, draw, facts, x, y, width, height, gap, value_size, label_size):
    """Two by two: the element, the share of damage it stops and the figure behind it."""
    tile, tall = (width - gap) / 2, (height - gap) / 2
    for index, stat in enumerate(facts['resists']):
        left, top = x + (index % 2) * (tile + gap), y + (index // 2) * (tall + gap)
        _tile(draw, left, top, tile, tall)
        icon = int(value_size * 1.15)
        _paste(card, stat['icon'], left + tile * 0.09, top + (tall - icon) / 2, icon)
        right = left + tile - tile * 0.1
        base.draw_text(draw, right, top + tall / 2 + value_size * 0.12,
                       '%d%%' % stat['percent'], 'num', value_size, base.INK['head'],
                       anchor='right')
        base.draw_text(draw, right, top + tall / 2 + value_size * 0.12 + label_size * 1.2,
                       base.number(stat['value']), 'regular', label_size, base.INK['muted'],
                       anchor='right')


def _elements(card, draw, facts, x, baseline, size, right):
    """The elements as named pills when they all fit, else as their pictures."""
    elements = facts['elements']
    room = sum(base.text_width(one['label'], 'semibold', size) + size * 1.5 for one in elements)
    for one in elements:
        if x + room <= right:
            x = base._chip(draw, x, baseline, one['label'], ELEMENT_INK[one['key']],
                           size) + size * 0.4
            room -= base.text_width(one['label'], 'semibold', size) + size * 1.5
        elif x + size * 1.3 <= right:
            _paste(card, _element_picture(one['key']), x, baseline - size * 1.1, size * 1.4)
            x += size * 1.6


def _strip(card, draw, stats, x, y, width, height, gap):
    """One line of small tiles, a short name or an element picture and the figure in each."""
    label_size, value_size, pad, icon = 11, 15, 5, 14
    while True:
        rooms = [2 * pad + 4 + base.text_width(base.number(one['value']), 'num', value_size)
                 + (icon if one['icon'] else base.text_width(one['label'], 'regular', label_size))
                 for one in stats]
        spare = (width - sum(rooms) - gap * (len(stats) - 1)) / max(1, len(stats))
        if spare >= 0 or label_size <= 8:
            break
        label_size -= 1
        value_size = max(12, value_size - 1)
    left = x
    for stat, room in zip(stats, rooms):
        tile = room + spare
        _tile(draw, left, y, tile, height)
        if stat['icon']:
            _paste(card, stat['icon'], left + pad, y + (height - icon) / 2, icon)
        else:
            base.draw_text(draw, left + pad, y + height / 2 + value_size * 0.34, stat['label'],
                           'regular', label_size, base.INK['muted'])
        base.draw_text(draw, left + tile - pad, y + height / 2 + value_size * 0.36,
                       base.number(stat['value']), 'num', value_size, base.INK['head'],
                       anchor='right')
        left += tile + gap


def draw_mini(facts):
    width, height = base.SIZES['mini']
    card = Image.new('RGBA', (width, height))
    draw = base._frame(card, width, height, 9)
    _portrait(card, draw, facts, 6, 6, 66)
    left, right = 78, width - 6
    base.draw_text(draw, left, 21, base.fit(facts['name'], 'semibold', 17, right - left),
                   'semibold', 17, base.INK['head'])
    meta = base._meta_line(facts, with_version=True)
    if base.text_width(meta, 'regular', 12) + 6 + 18 * len(facts['elements']) > right - left:
        meta = base._meta_line(facts)
    after = base.draw_text(draw, left, 37, base.fit(meta, 'regular', 12, right - left),
                           'regular', 12, base.INK['muted'])
    _elements(card, draw, facts, after + 6, 37, 11, right)
    slot = 29
    most = max(base.mini_rows(len(facts['items'])))
    _rows(card, draw, facts['items'], left, 43, slot, (right - left - most * slot) / (most - 1), 3)
    if facts['best_turn']:
        label = facts['best_turn_word']
        size = _shrunk(label, 'semibold', 11, 10, 68)
        base.draw_text(draw, 39, 87, base.fit(label, 'semibold', size, 68), 'semibold', size,
                       base.INK['muted'], anchor='center')
        base.draw_text(draw, 39, 105, base.number(facts['best_turn']), 'num', 20,
                       base.INK['gold'], anchor='center')
    _strip(card, draw, facts['core'] + facts['masteries'][:1], 6, 109, width - 12, 24, 3)
    base.draw_text(draw, 8, 148, base.SITE_NAME, 'display', 13, base.INK['gold'])
    base.draw_text(draw, right - 2, 147, base.SITE_HOST, 'regular', 11, base.INK['muted'],
                   anchor='right')
    return card


def draw_medium(facts):
    width, height = base.SIZES['medium']
    card = Image.new('RGBA', (width, height))
    draw = base._frame(card, width, height, 12)
    _portrait(card, draw, facts, 14, 12, 80)
    left, right = 108, width - 16
    room = 0
    if facts['best_turn']:
        room = max(base.text_width(base.number(facts['best_turn']), 'num', 32),
                   base.text_width(facts['best_turn_label'], 'semibold', 12)) + 18
    base.draw_text(draw, left, 42, base.fit(facts['name'], 'semibold', 25, right - left - room),
                   'semibold', 25, base.INK['head'])
    meta = base.fit(base._meta_line(facts, with_version=True), 'regular', 15, right - left - room)
    after = base.draw_text(draw, left, 68, meta, 'regular', 15, base.INK['muted'])
    _elements(card, draw, facts, after + 10, 68, 12, right - room)
    base._best_turn(draw, right, 36, 72, facts, 12, 32, 'right')
    draw.line([(16, 104), (width - 16, 104)], fill=EDGE, width=1)
    size, gap = 46, 7
    _rows(card, draw, facts['items'], 16, 114, size, gap, gap)
    block = 16 + 7 * size + 6 * gap + 14
    _resists(card, draw, facts, block, 114, width - 16 - block, 2 * size + gap, gap, 19, 11)
    _tiles(card, draw, facts['core'] + facts['masteries'][:2], 16, 226, width - 32, 50, 7, 19, 11,
           narrow=62)
    base.draw_text(draw, 18, 301, base.SITE_HOST, 'regular', 13, base.INK['muted'])
    base.draw_text(draw, width - 18, 302, base.SITE_NAME, 'display', 19, base.INK['gold'],
                   anchor='right')
    return card


def draw_large(facts):
    width, height = base.SIZES['large']
    card = Image.new('RGBA', (width, height))
    draw = base._frame(card, width, height, 18)
    _portrait(card, draw, facts, 34, 32, 136)
    left, right = 194, width - 36
    room = 0
    if facts['best_turn']:
        room = max(base.text_width(base.number(facts['best_turn']), 'num', 62),
                   base.text_width(facts['best_turn_label'], 'semibold', 21)) + 30
    base._best_turn(draw, right, 74, 136, facts, 21, 62, 'right')
    base.draw_text(draw, left, 76, base.fit(facts['name'], 'semibold', 44, right - left - room),
                   'semibold', 44, base.INK['head'])
    meta = base.fit(base._meta_line(facts, with_version=True), 'regular', 23, right - left - room)
    after = base.draw_text(draw, left, 116, meta, 'regular', 23, base.INK['muted'])
    _elements(card, draw, facts, after + 14, 116, 17, right - room)
    if facts['author']:
        x = base.draw_text(draw, left, 154, '%s ' % facts['by'], 'regular', 20, base.INK['muted'])
        x = base.draw_text(draw, x, 154,
                           base.fit(facts['author'], 'semibold', 20, right - x - room - 150),
                           'semibold', 20, base.INK['text'])
        if facts['supporter']:
            base._supporter_pill(draw, x + 12, 154, facts, 14)
    size, gap = 88, 10
    _rows(card, draw, facts['items'], 34, 190, size, gap, gap)
    block = 34 + 7 * size + 6 * gap + 24
    _resists(card, draw, facts, block, 190, width - 34 - block, 2 * size + gap, gap, 38, 18)
    _tiles(card, draw, facts['core'], 34, 392, width - 68, 74, gap, 32, 16)
    _tiles(card, draw, facts['masteries'], 34, 476, width - 68, 74, gap, 32, 16)
    base.draw_text(draw, 36, 598, base.SITE_HOST, 'regular', 24, base.INK['muted'])
    base.draw_text(draw, width - 36, 601, base.SITE_NAME, 'display', 38, base.INK['gold'],
                   anchor='right')
    return card


DRAWERS = {'mini': draw_mini, 'medium': draw_medium, 'large': draw_large}
