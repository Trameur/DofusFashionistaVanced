# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Codes, texts and answers made of absurd values are read or refused by the Wakfu import."""

import random
import struct
import unittest
import zlib

from django.http import QueryDict

from chardata import wakfu_forge_code as forge
from chardata import wakfu_outside_form
from chardata.fashionista_build import FormatError
from chardata.wakfu_solution_for_tests import ResultPageCase, pieces
from fashionistapulp import wakfu_sublimations

SEED = 7
CODES, TEXTS = 140, 80
ABSURD = (0, 1, 5, -1, None, 2 ** 63, 2 ** 64 - 1, -2 ** 63, float('nan'), float('inf'), 1e30,
          '9' * 9, 'x', '<b>', [], [[[]]], 245, 999999, 31000, 20000)
FRAGMENTS = ('Iop lvl 245 ', '<script>', '1-2-3-4-5-6-7-8', '9' * 20 + '-1-2-3-4-5-6', '1:2-3:4',
             '9' * 22 + ':1-2:' + '9' * 20, '{"buildCode":"x"}', '[{"name":null,"buildCode":5}]',
             '{' * 40, '\x00', '\u00e9' * 700, '\u202e', 'level 99999999999', 'x4 ', 'casque: ',
             '|' * 600, 'https://a.invalid/' + 'c' * 500, '[[[[' * 200, 'refreshment ', 'Cra ')


def packed(value):
    """The msgpack of a value, those a build never holds included."""
    if isinstance(value, list):
        size = len(value)
        head = bytes((0x90 | size,)) if size < 16 else struct.pack('>BH', 0xdc, size)
        return head + b''.join(map(packed, value))
    if value is None:
        return b'\xc0'
    if isinstance(value, float):
        return b'\xcb' + struct.pack('>d', value)
    if isinstance(value, str):
        return bytes((0xd9, len(value))) + value.encode('ascii')
    return b'\xcf' + struct.pack('>Q', value) if value >= 0 else b'\xd3' + struct.pack('>q', value)


def code_of(sheet):
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    return forge._to_code(packer.compress(packed(sheet)) + packer.flush())


@unittest.skipIf(wakfu_sublimations.load() is None,
                 'generate_wakfu_special_items.py has not been run')
class AHostileWakfuCodeIsReadOrRefusedAndNeverBreaks(ResultPageCase):

    def setUp(self):
        super().setUp()
        self.chance = random.Random(SEED)
        self.items = sorted(pieces().values())

    def one_of(self, *usual):
        return self.chance.choice(ABSURD if self.chance.random() < self.absurd else usual)

    def slot(self):
        if self.chance.random() < .3:
            return self.one_of(None)
        runes = [[self.one_of(27094, 27097), self.one_of(1, 11), self.one_of(1, 2, 3)]
                 for _ in range(self.chance.randint(0, 6))]
        return [self.one_of(*self.items), self.one_of(1, 15), runes, self.one_of(None, 27152)]

    def sheet(self):
        self.absurd = self.chance.choice((.01, .03, .1, .3))
        return [forge.VERSION, self.one_of(1, 8, 18), self.one_of(1, 120, 245),
                *(self.one_of(0, 3) for _ in forge.APTITUDES),
                *(self.slot() for _ in forge.SLOTS),
                *(self.one_of(0, 4000, 5150)
                  for _ in range(forge.ACTIVES + forge.PASSIVES + 2))]

    def answers(self):
        given = QueryDict(mutable=True)
        if self.chance.random() < .5:
            choose = self.chance.choice
            given.update({
                'answered': '1', 'role': choose(('damage', 'heal', 'x', '')),
                'class': choose(('8', '99', '-1', '9' * 30, 'x')),
                'level': choose(('245', '0', '-5', '9' * 30, '')), 'reach': 'melee',
                'build': choose(('0', '-3', '9' * 25)), 'pick_0': choose(('1', '9' * 25))})
            given.setlist('element', ['fire', 'x'])
        return given

    def read(self, texts):
        """How many texts were read and refused; any other error fails with its number."""
        read = refused = 0
        for number, text in enumerate(texts):
            given = self.answers()
            with self.subTest(number=number, seed=SEED):
                try:
                    wakfu_outside_form.context(wakfu_outside_form.read(text, given), given)
                    read += 1
                except FormatError:
                    refused += 1
        return read, refused

    def test_codes_of_absurd_values(self):
        read, refused = self.read(code_of(self.sheet()) for _ in range(CODES))
        self.assertTrue(read and refused)
        self.assertEqual(CODES, read + refused)

    def test_codes_with_one_absurd_value(self):
        def nearly(place):
            sheet = [forge.VERSION, 8, 245, *(0 for _ in forge.APTITUDES),
                     *(None for _ in forge.SLOTS),
                     *(0 for _ in range(forge.ACTIVES + forge.PASSIVES + 2))]
            sheet[3 + len(forge.APTITUDES)] = [self.items[0], 1, [], None]
            sheet[place] = self.chance.choice(ABSURD)
            return code_of(sheet)
        read, refused = self.read(map(nearly, range(1, forge.LENGTH)))
        self.assertTrue(read)
        self.assertEqual(forge.LENGTH - 1, read + refused)

    def test_texts_of_absurd_fragments(self):
        texts = ['\n'.join(''.join(self.chance.choices(FRAGMENTS, k=self.chance.randint(1, 5)))
                           for _ in range(self.chance.randint(1, 12))) for _ in range(TEXTS)]
        read, refused = self.read(texts)
        self.assertTrue(read and refused)
        self.assertEqual(TEXTS, read + refused)
