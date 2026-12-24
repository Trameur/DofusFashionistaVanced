# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The build code of WakForge: 11 bits a character, raw deflate, then a msgpack list.

The layout of the list is the one its open source reads back: class, level, characteristic
points, the 14 slots in the alphabetical order of their names, spells, epic and relic
sublimations."""

import collections
import itertools
import re
import struct
import zlib

from fashionistapulp.wakfu_runes import RUNE_COLOURS, WHITE
from fashionistapulp.wakfu_slots import SOLVED_SLOTS

VERSION = 1
MAX_CODE = 4000
MAX_BYTES = 16384
SOCKETS = 4
NOTHING = -1
RELIC, EPIC = 5, 7

BREEDS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 19)
# None: control and damage, a point the game no longer has
APTITUDES = (1, 16, 17, 27, 36, 23, 26, 30, 31, 18, 19, 20, 21, 37,
             9, 10, 11, 12, 13, 14, 15, 34, 2, 3, 4, 5, None, 8, 35)
SLOTS = tuple(sorted(SOLVED_SLOTS))
ELEMENT_BITS = (('fire', 1), ('earth', 2), ('water', 4), ('air', 8))
ACTIVES, PASSIVES = 12, 6
LENGTH = 3 + len(APTITUDES) + len(SLOTS) + ACTIVES + PASSIVES + 2

_ALPHABET_RANGES = (
    'd8 b5 ba c0-d6 d9-f6 f8-2af 370-373 376-377 37b-37d 37f 386 388-38a 38c 38e-3a1 3a3-3f5 '
    '3f7-481 48a-52f 531-556 561-587 60f 660-669 6de 6e9 6f0-6f9 904-939 93d 950 960-961 '
    '966-96f 972-980 985-98c 98f-990 993-9a8 9aa-9b0 9b2 9b6-9b9 9bd 9ce 9e0-9e1 9e6-9f1 '
    '9f4-9f9 a05-a0a a0f-a10 a13-a28 a2a-a30 a32 a35 a38-a39 a5c a66-a6f a72-a74 a85-a8d '
    'a8f-a91 a93-aa8 aaa-ab0 ab2-ab3 ab5-ab9 abd ad0 ae0-ae1 ae6-aef af9 b05-b0c b0f-b10 '
    'b13-b28 b2a-b30 b32-b33 b35-b39 b3d b5f-b61 b66-b6f b71-b77 b83 b85-b8a b8e-b90 b92-b95 '
    'b99-b9a b9c b9e-b9f ba3-ba4 ba8-baa bae-bb9 bd0 be6-bf8 bfa c05-c0c c0e-c10 c12-c28 '
    'c2a-c39 c3d c58-c5a c60-c61 c66-c6f c85-c8c c8e-c90 c92-ca8 caa-cb3 cb5-cb9 cbd cde '
    'ce0-ce1 ce6-cef cf1-cf2 d05-d0c d0e-d10 d12-d3a d3d d60-d61 d66-d75 d7a-d7f d85-d96 '
    'd9a-db1 db3-dbb dbd dc0-dc6 e01-e30 e32 e40-e45 e50-e59 e81-e82 e84 e87-e88 e8a e8d '
    'e94-e97 e99-e9f ea1-ea3 ea5 ea7 eaa-eab ead-eb0 eb2 ebd ec0-ec4 ed0-ed9 edc-edd f00 '
    'f02-f03 f13 f15 f14 f16-f17 f20-f29 f40-f42 f44-f47 f49-f4c f4e-f51 f53-f56 f58-f5b '
    'f5d-f68 f6a-f6c f85 f88-f8b fbf-fc5 fc7-fcc fce-fd4 109e-109f 1000-102a 103f-1055 '
    '105a-105d 1061 1065-1066 106e-1070 1075-1081 108e 1090-1099 10a0-10c5 10d0-10f3 fbe')
_TAIL = ''.join(map(chr, (0xf0d, 0xf0e, 0xf0f, 0xf10, 0xf11, 0xf06, 0xf08, 0xf12)))


def _alphabet():
    for one in _ALPHABET_RANGES.split():
        first, _dash, last = one.partition('-')
        yield from map(chr, range(int(first, 16), int(last or first, 16) + 1))


ALPHABET = ''.join(_alphabet())
_INDEX = {char: index for index, char in enumerate(ALPHABET)}
_CODE = re.compile('[%s]{24,}[%s]?' % (re.escape(ALPHABET), re.escape(_TAIL)))

# runes: ((colour, rune id, tier), ...); elements: names, for the lines spread over elements
Slot = collections.namedtuple('Slot', 'item elements runes sublimation',
                              defaults=(None, (), (), None))
Sheet = collections.namedtuple(
    'Sheet', 'breed level aptitudes slots actives passives epic relic')


class CodeError(ValueError):
    """A code that does not hold a build."""


def find(text):
    """The code written in a text, None without one."""
    found = _CODE.search(text)
    return found.group() if found else None


def _to_bytes(code):
    held = bits = 0
    last = len(code) - 1
    out = bytearray()
    for place, char in enumerate(code):
        if char in _INDEX:
            width = 11 if place < last else 11 - 11 * len(code) % 8
            value = _INDEX[char]
        elif char in _TAIL and place == last:
            width, value = 8 - bits, _TAIL.index(char)
        else:
            raise CodeError('a character of no code')
        if value >> width:
            raise CodeError('a last character too large')
        held, bits = held << width | value, bits + width
        while bits >= 8:
            bits -= 8
            out.append(held >> bits)
            held &= (1 << bits) - 1
    return bytes(out)


def _to_code(data):
    held = bits = 0
    out = []
    for byte in data:
        held, bits = held << 8 | byte, bits + 8
        if bits >= 11:
            bits -= 11
            out.append(ALPHABET[held >> bits])
            held &= (1 << bits) - 1
    if bits:
        out.append(_TAIL[held] if bits <= 3 else ALPHABET[held])
    return ''.join(out)


def _inflate(data):
    reader = zlib.decompressobj(-15)
    try:
        out = reader.decompress(data, MAX_BYTES)
    except zlib.error as error:
        raise CodeError('not deflate') from error
    if reader.unconsumed_tail or not reader.eof:
        raise CodeError('cut short or too long')
    return out


_NUMBERS = {0xcc: '>B', 0xcd: '>H', 0xce: '>I', 0xcf: '>Q',
            0xd0: '>b', 0xd1: '>h', 0xd2: '>i', 0xd3: '>q', 0xca: '>f', 0xcb: '>d'}


class _Unpacker:
    """The part of msgpack a build code uses: whole numbers, short texts, null and lists."""

    def __init__(self, data):
        self.data = data
        self.at = 0

    def take(self, size):
        found = self.data[self.at:self.at + size]
        if len(found) < size:
            raise CodeError('cut short')
        self.at += size
        return found

    def number(self, kind):
        return struct.unpack(kind, self.take(struct.calcsize(kind)))[0]

    def read(self, depth=0):
        tag = self.take(1)[0]
        if tag < 0x80:
            return tag
        if tag >= 0xe0:
            return tag - 0x100
        if tag in _NUMBERS:
            return self.number(_NUMBERS[tag])
        if 0x90 <= tag < 0xa0 or tag == 0xdc:
            size = tag & 0x0f if tag != 0xdc else self.number('>H')
            if depth > 3:
                raise CodeError('lists too deep')
            return [self.read(depth + 1) for _ in range(size)]
        if 0xa0 <= tag < 0xc0 or tag == 0xd9:
            size = tag & 0x1f if tag != 0xd9 else self.number('>B')
            return self.take(size).decode('utf-8', 'replace')
        if tag in (0xc0, 0xc2):
            return None
        raise CodeError('a value no build code holds')


def _pack(value):
    if isinstance(value, (list, tuple)):
        size = len(value)
        head = bytes((0x90 | size,)) if size < 16 else struct.pack('>BH', 0xdc, size)
        return head + b''.join(map(_pack, value))
    if -32 <= value < 128:
        return struct.pack('>b', value)
    kinds = ((0xcc, '>B'), (0xcd, '>H'), (0xce, '>I')) if value > 0 else ((0xd1, '>h'),)
    for tag, kind in kinds:
        if value < 1 << 8 * struct.calcsize(kind):
            return bytes((tag,)) + struct.pack(kind, value)
    raise ValueError(value)


def _whole(value, default=None):
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) < 10:
        return int(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value if type(value) is int else default


def _ident(value):
    found = _whole(value, NOTHING)
    return found if found > 0 else None


def _slot(given):
    if not isinstance(given, list) or len(given) < 4:
        return Slot()
    item, bits, runes, sublimation = given[:4]
    bits = _whole(bits, 0)
    held = []
    for one in runes if isinstance(runes, list) else ():
        if isinstance(one, list) and len(one) == 3 and _ident(one[0]):
            colour = _whole(one[2])
            held.append((colour if colour in RUNE_COLOURS else WHITE, _ident(one[0]),
                         _whole(one[1], 1)))
    return Slot(_ident(item), tuple(name for name, bit in ELEMENT_BITS if bits & bit),
                tuple(held), _ident(sublimation))


def read(code):
    """The Sheet of a code; CodeError when it holds no build."""
    if len(code) > MAX_CODE:
        raise CodeError('too long')
    values = _Unpacker(_inflate(_to_bytes(code))).read()
    if not isinstance(values, list) or len(values) != LENGTH or values[0] != VERSION:
        raise CodeError('not the list of a build')
    rest = iter(values[1:])

    def some(count):
        return list(itertools.islice(rest, count))
    breed, level = map(_whole, some(2))
    points = map(_whole, some(len(APTITUDES)))
    aptitudes = {ident: spent for ident, spent in zip(APTITUDES, points) if spent and spent > 0}
    slots = {name: held for name, held in zip(SLOTS, map(_slot, some(len(SLOTS))))
             if held != Slot()}
    actives, passives = ([one for one in map(_ident, some(count)) if one]
                         for count in (ACTIVES, PASSIVES))
    epic, relic = map(_ident, some(2))
    return Sheet(BREEDS[breed] if breed is not None and 0 <= breed < len(BREEDS) else None,
                 level, aptitudes, slots, tuple(actives), tuple(passives), epic, relic)


def _padded(values, count):
    return (list(values) + [NOTHING] * count)[:count]


def write(sheet):
    """The code of a Sheet; ValueError for a class WakForge does not have."""
    values = [VERSION, BREEDS.index(sheet.breed), sheet.level]
    values += [sheet.aptitudes.get(ident, 0) for ident in APTITUDES]
    for name in SLOTS:
        held = sheet.slots.get(name, Slot())
        runes = [[rune, tier, colour if colour in RUNE_COLOURS else NOTHING]
                 for colour, rune, tier in held.runes]
        runes += [[NOTHING] * 3 for _ in range(SOCKETS - len(runes))]
        values.append([
            held.item or NOTHING,
            sum(bit for one, bit in ELEMENT_BITS if one in held.elements)
            if held.item else [0, 0, 0],
            runes, held.sublimation or NOTHING])
    values += _padded(sheet.actives, ACTIVES) + _padded(sheet.passives, PASSIVES)
    values += [sheet.epic or NOTHING, sheet.relic or NOTHING]
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    return _to_code(packer.compress(_pack(values)) + packer.flush())
