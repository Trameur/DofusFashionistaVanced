# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""RoxxSolver V1 stuff token: the build link DofusBook and roxxsolver.com read.

encode(norm) and decode(token) work on plain norm fields; the helpers below
translate them to our classes, stat keys, slots and characteristic points.
"""

import base64
import binascii
import math
import struct

from chardata.dofusbook_import import FM_CODES

VERSION = 1

# DofusBook's route segment for the norm, in their /equipement/<mode>/objets
DOFUSBOOK_MODE = 'dofus-fashionista'
OTHER_DOFUSBOOK_MODES = ('roxx-solver',)

SLOT_COUNT = 16

# Their slot codes, norm order
SLOTS = ('ar', 'br', 'ch', 'am', 'a1', 'a2', 'ce', 'ca', 'bo', 'fa',
         'd1', 'd2', 'd3', 'd4', 'd5', 'd6')

# Our item type for each slot
SLOT_TYPES = ('Weapon', 'Shield', 'Hat', 'Amulet', 'Ring', 'Ring', 'Belt',
              'Cloak', 'Boots', 'Pet', 'Dofus', 'Dofus', 'Dofus', 'Dofus',
              'Dofus', 'Dofus')

TYPE_BY_SLOT = dict(zip(SLOTS, SLOT_TYPES))

CHARACTERISTICS = ('vi', 'fo', 'in', 'ch', 'ag', 'sa')

STATS = ('vi', 'fo', 'in', 'ch', 'ag', 'sa', 'pu', 'cc', 'pa', 'pm', 'po',
         'ic', 'dmg', 'rv', 'dnf', 'dtf', 'dff', 'def', 'daf', 'so', 'pp',
         'ii', 'pd', 'rnp', 'rtp', 'rfp', 'rep', 'rap', 'ta', 'fu', 'rn', 'rt',
         'rf', 're', 'ra', 'rpa', 'rpm', 'epa', 'epm', 'rc', 'rp', 'dc', 'dp',
         'pip', 'pi', 'dm', 'dd', 'ds', 'dw', 'deg', 'rm', 'rd', 'rw')

# Element 1 to 4, weapon_forge.ELEMENTS order; 0 is no potion
ELEMENT_COUNT = 4

# Potion bit to the percent of the neutral roll it keeps
POTION_PERCENT = {0: 10, 1: 100}

MAX_CAPITAL = (1 << 10) - 1
MAX_NAME_BYTES = 255
MAX_TOKEN_LENGTH = 4096
MAX_LEVEL = 200

# Added to the build name our links carry, taken off again on import
SITE_NAME = 'Dofus Fashionista'
NAME_SUFFIX = ' - ' + SITE_NAME

# Cost of one point in each tier of get_soft_caps_for: 1:2, 1:1, 2:1 ... 5:1
TIER_PRICES = (0.5, 1, 2, 3, 4, 5)


def empty():
    return {'level': MAX_LEVEL, 'class': 0, 'gender': 0,
            'ids': [0] * SLOT_COUNT, 'capital': [0] * 6, 'scrolls': [0] * 6,
            'pieces': [[] for _ in range(SLOT_COUNT)], 'global': [],
            'name': '', 'element': 0, 'potion': 1}


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def _pack10(values):
    bits = ''.join(format(v, '010b') for v in values)
    bits += '0' * (-len(bits) % 8)
    return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))


def _lines(lines):
    out = bytearray([len(lines)])
    for stat, value in lines:
        out += bytes([stat]) + struct.pack('>h', value)
    return out


def encode(norm):
    """The token for a dict shaped like empty(); ValueError when a field does not fit."""
    try:
        return _encode(dict(empty(), **norm))
    except (struct.error, OverflowError) as error:
        raise ValueError(str(error))


def _encode(norm):
    level, gender, char_class = norm['level'], norm['gender'], norm['class']
    if not (1 <= level <= MAX_LEVEL and gender in (0, 1) and 0 <= char_class < 20):
        raise ValueError('level, class or gender out of the norm')
    out = bytearray([VERSION])
    out += b'\x01' + struct.pack('>H', ((level - 1) * 20 + char_class) * 2 + gender)

    ids = norm['ids']
    mask = sum(1 << i for i, ankama in enumerate(ids) if ankama)
    if mask:
        out += b'\x02' + struct.pack('>H', mask)
        out += b''.join(struct.pack('>H', ankama) for ankama in ids if ankama)

    capital = norm['capital']
    if any(not 0 <= points <= MAX_CAPITAL for points in capital):
        raise ValueError('capital out of the norm')
    mask = sum(1 << i for i, points in enumerate(capital) if points)
    if mask:
        out += bytes([3, mask]) + _pack10([points for points in capital if points])

    scrolls = norm['scrolls']
    mask = sum(1 << i for i, scroll in enumerate(scrolls) if scroll)
    if mask:
        out += bytes([4, mask]) + bytes(scroll for scroll in scrolls if scroll)

    pieces = norm['pieces']
    mask = sum(1 << i for i, lines in enumerate(pieces) if lines)
    if mask:
        out += b'\x05' + struct.pack('>H', mask)
        for lines in pieces:
            if lines:
                out += _lines(lines)

    if norm['global']:
        out += b'\x06' + _lines(norm['global'])

    name = norm['name'].encode('utf-8')
    if norm['name'].strip():
        if len(name) > MAX_NAME_BYTES:
            raise ValueError('name longer than the norm')
        out += bytes([7, len(name)]) + name

    if norm['element']:
        if not 1 <= norm['element'] <= ELEMENT_COUNT or norm['potion'] not in (0, 1):
            raise ValueError('weapon element out of the norm')
        out += bytes([8, (norm['element'] << 1) | norm['potion']])
    return _b64url(bytes(out))


def raw_bytes(token):
    """The token's bytes, None when it is not base64url."""
    if not isinstance(token, str) or not token or len(token) > MAX_TOKEN_LENGTH:
        return None
    try:
        return base64.urlsafe_b64decode(token + '=' * (-len(token) % 4))
    except (binascii.Error, ValueError):
        return None


def is_token(token):
    """Whether the text opens like a norm token; decode() still has the last word."""
    raw = raw_bytes(token)
    return bool(raw) and raw[0] == VERSION


class _Reader:

    def __init__(self, raw):
        self.raw, self.at = raw, 0

    def take(self, count):
        if self.at + count > len(self.raw):
            raise ValueError('the token ends too early')
        piece = self.raw[self.at:self.at + count]
        self.at += count
        return piece

    def byte(self):
        return self.take(1)[0]

    def uint16(self):
        return struct.unpack('>H', self.take(2))[0]

    def lines(self):
        return [(self.byte(), struct.unpack('>h', self.take(2))[0])
                for _ in range(self.byte())]


def decode(token):
    """The norm fields, like empty(); ValueError on a damaged token."""
    raw = raw_bytes(token)
    if not raw or raw[0] != VERSION:
        raise ValueError('not a norm token')
    norm = empty()
    reader = _Reader(raw)
    reader.at = 1
    while reader.at < len(raw):
        tag = reader.byte()
        if tag == 1:
            value = reader.uint16()
            norm['gender'] = value % 2
            norm['class'] = value // 2 % 20
            norm['level'] = value // 40 + 1
        elif tag == 2:
            mask = reader.uint16()
            for slot in range(SLOT_COUNT):
                if mask & (1 << slot):
                    norm['ids'][slot] = reader.uint16()
        elif tag == 3:
            mask = reader.byte()
            slots = [i for i in range(6) if mask & (1 << i)]
            packed = reader.take((len(slots) * 10 + 7) // 8)
            bits = ''.join(format(b, '08b') for b in packed)
            for n, i in enumerate(slots):
                norm['capital'][i] = int(bits[n * 10:(n + 1) * 10], 2)
        elif tag == 4:
            mask = reader.byte()
            for i in range(6):
                if mask & (1 << i):
                    norm['scrolls'][i] = reader.byte()
        elif tag == 5:
            mask = reader.uint16()
            for slot in range(SLOT_COUNT):
                if mask & (1 << slot):
                    norm['pieces'][slot] = reader.lines()
        elif tag == 6:
            norm['global'] = reader.lines()
        elif tag == 7:
            norm['name'] = reader.take(reader.byte()).decode('utf-8', 'replace')
        elif tag == 8:
            value = reader.byte()
            norm['potion'] = value & 1
            norm['element'] = (value >> 1) & 7
        else:
            # Unknown tag: the norm stops reading there
            break
    return norm


def cut_name(name, suffix=''):
    """name + suffix in at most MAX_NAME_BYTES, the name cut on a character boundary."""
    room = MAX_NAME_BYTES - len(suffix.encode('utf-8'))
    kept = name.encode('utf-8')[:max(room, 0)].decode('utf-8', 'ignore')
    return (kept + suffix).strip()


def link_name(name):
    """Our build name as their link carries it; a blank name sends the site name alone."""
    if not (name or '').strip():
        return SITE_NAME
    return cut_name(name, NAME_SUFFIX)


def class_index(char_class):
    """Norm class of our class key, None for a class the norm has no number for."""
    from chardata.character_look import CLASS_TO_BREED
    breed = CLASS_TO_BREED.get(char_class)
    if breed is None:
        return None
    index = breed - 1 if breed < 19 else breed - 2
    return index if 0 <= index < 20 else None


def class_name(index):
    from chardata.character_look import CLASS_TO_BREED
    breed = index + 1 if index < 18 else index + 2
    return next((name for name, number in CLASS_TO_BREED.items()
                 if number == breed), None)


def stat_index_by_key():
    """{our stat key: norm stat index}."""
    return {FM_CODES[code]: index for index, code in enumerate(STATS)
            if code in FM_CODES}


def stat_key(index):
    """Our stat key for a norm stat index, None when we have none."""
    if not 0 <= index < len(STATS):
        return None
    return FM_CODES.get(STATS[index])


def characteristic_keys():
    """Our stat key per norm characteristic, norm order."""
    return [FM_CODES[code] for code in CHARACTERISTICS]


def capital_for(base, caps):
    """Capital points a base value costs; scrolls do not move the tiers."""
    from fashionistapulp.dofus_constants import tier_widths_after_scroll
    cost, left = 0, max(int(base), 0)
    for price, width in zip(TIER_PRICES, tier_widths_after_scroll(caps, 0)):
        taken = left if width is None else min(left, width)
        cost += taken * price
        left -= taken
        if not left:
            break
    if left:
        return None
    return int(math.ceil(cost))


def base_for(capital, caps):
    """Highest base value the capital pays for."""
    low, high = 0, 2 * max(int(capital), 0)
    while low < high:
        middle = (low + high + 1) // 2
        cost = capital_for(middle, caps)
        if cost is not None and cost <= capital:
            low = middle
        else:
            high = middle - 1
    return low


def item_in_slot(structure, ankama, type_name):
    """The catalogue piece of this type, even when a mount shares its id."""
    item = structure.items_dict_ankama.get(ankama)
    if type_name is None or item is None or structure.get_type_name_by_id(item.type) == type_name:
        return item
    return next((other for other in structure.get_items_list()
                 if other.ankama_id == ankama
                 and structure.get_type_name_by_id(other.type) == type_name), None)


def default_rolls(item):
    """{stat id: the value DofusBook puts on a line it got no forgemagie for}: the end nearest zero on a malus."""
    rolls = {}
    ranges = getattr(item, 'stat_ranges', None) or {}
    for stat_id, value in item.stats or ():
        low, high = ranges.get(stat_id, (value, value))
        rolls[stat_id] = rolls.get(stat_id, 0) + max(low, high)
    return rolls


def catalogue_rolls(item):
    """{stat id: our own value of the line}, lines listed twice added up."""
    rolls = {}
    for stat_id, value in item.stats or ():
        rolls[stat_id] = rolls.get(stat_id, 0) + value
    return rolls
