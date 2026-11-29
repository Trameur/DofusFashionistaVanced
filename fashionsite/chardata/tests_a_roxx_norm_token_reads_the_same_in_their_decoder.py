# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A RoxxSolver norm token reads back the same fields in our decoder and in DofusBook's, and a damaged one never crashes."""

import json
import os
import random
import shutil
import subprocess
import tempfile
import unittest

from django.test import SimpleTestCase

from chardata import roxx_norm
from chardata.character_look import CLASS_TO_BREED
from fashionistapulp.dofus_constants import get_soft_caps_for

# Their decoder, taken out of their page bundle; never shipped with the site
DECODER = os.environ.get('ROXX_NORM_DECODER') or os.path.expanduser(
    '~/Documents/fashionista-loop/dofusbook_norm/their_decoder.js')

RUNNER = """globalThis.atob = s => Buffer.from(s, 'base64').toString('latin1');
const { Gc } = require(process.argv[2]);
process.stdout.write(JSON.stringify(process.argv.slice(3).map(token => Gc(token))));
"""


def full_norm():
    return {
        'level': 187, 'class': 18, 'gender': 1,
        'ids': [8098, 18670, 14063, 14080, 14077, 14089, 14081, 958, 14078, 12541,
                21451, 21452, 21453, 21995, 21996, 0xffff],
        'capital': [995, 0, 3, 1023, 1, 512],
        'scrolls': [100, 100, 0, 1, 0, 255],
        'pieces': [[(8, 1)], [], [(1, -12), (52, 300)], [], [], [], [], [], [], [(0, -32768)],
                   [], [], [], [], [], [(9, 32767)]],
        'global': [(0, 5), (40, -3)],
        'name': roxx_norm.cut_name('Forgelance ' + 'é' * 200, roxx_norm.NAME_SUFFIX),
        'element': 4, 'potion': 0,
    }


def random_norm(seed):
    pick = random.Random(seed)
    lines = lambda: [(pick.randrange(len(roxx_norm.STATS)), pick.randint(-500, 500))
                     for _ in range(pick.randint(0, 4))]
    return {
        'level': pick.randint(1, 200), 'class': pick.randrange(20), 'gender': pick.randint(0, 1),
        'ids': [pick.choice((0, pick.randint(1, 0xffff))) for _ in range(16)],
        'capital': [pick.choice((0, pick.randint(1, 1023))) for _ in range(6)],
        'scrolls': [pick.choice((0, 100, pick.randint(1, 255))) for _ in range(6)],
        'pieces': [lines() for _ in range(16)],
        'global': lines(),
        'name': pick.choice(('', 'Iop terre', 'Crâ de feu')),
        'element': pick.randint(0, 4), 'potion': pick.randint(0, 1),
    }


def as_theirs(norm):
    """Our decoded fields in their decoder's shape."""
    return {
        'niveau': norm['level'], 'classe': norm['class'], 'sexe': norm['gender'],
        'ids_ankama_items': norm['ids'], 'caracteristiques': norm['capital'],
        'parchotages': norm['scrolls'],
        'forgemagie_items': [[{'index_stat': s, 'valeur': v} for s, v in lines]
                             for lines in norm['pieces']],
        'forgemagie_globale': [{'index_stat': s, 'valeur': v} for s, v in norm['global']],
        'nom': norm['name'], 'forgemagie_arme': norm['element'],
        'potion_fm_arme': norm['potion'],
    }


def their_decoding(tokens):
    folder = tempfile.mkdtemp()
    try:
        runner = os.path.join(folder, 'run.js')
        with open(runner, 'w', encoding='utf-8') as handle:
            handle.write(RUNNER)
        out = subprocess.run(['node', runner, os.path.abspath(DECODER)] + list(tokens),
                             capture_output=True, check=True, timeout=60)
        return json.loads(out.stdout.decode('utf-8'))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@unittest.skipUnless(shutil.which('node') and os.path.isfile(DECODER),
                     'node or their decoder is not on this machine')
class TheirDecoderReadsOurFieldsTests(SimpleTestCase):

    def test_every_field_of_a_full_token_reads_the_same(self):
        norm = full_norm()
        theirs = their_decoding([roxx_norm.encode(norm)])[0]
        for key, value in as_theirs(roxx_norm.decode(roxx_norm.encode(norm))).items():
            with self.subTest(field=key):
                self.assertEqual(value, theirs[key])
        self.assertEqual(norm['name'], theirs['nom'])

    def test_random_tokens_read_the_same(self):
        norms = [random_norm(seed) for seed in range(40)]
        theirs = their_decoding([roxx_norm.encode(norm) for norm in norms])
        for seed, (norm, their) in enumerate(zip(norms, theirs)):
            with self.subTest(seed=seed):
                ours = as_theirs(roxx_norm.decode(roxx_norm.encode(norm)))
                self.assertEqual(ours, {key: their[key] for key in ours})

    def test_a_token_with_no_field_is_their_default_build(self):
        theirs = their_decoding([roxx_norm.encode({})])[0]
        self.assertEqual(as_theirs(roxx_norm.empty()),
                         {key: theirs[key] for key in as_theirs(roxx_norm.empty())})


class TheBytesFollowTheNormTests(SimpleTestCase):

    def raw(self, norm):
        return roxx_norm.raw_bytes(roxx_norm.encode(norm))

    def test_version_then_level_class_and_sex_in_one_big_endian_word(self):
        raw = self.raw({'level': 200, 'class': 7, 'gender': 1})
        self.assertEqual(bytes([1, 1]) + (((199 * 20 + 7) * 2 + 1)).to_bytes(2, 'big'), raw)

    def test_the_capital_is_packed_ten_bits_each_most_significant_first(self):
        raw = self.raw({'capital': [0, 1023, 0, 1, 0, 0]})
        self.assertEqual(bytes([3, 0b001010, 0b11111111, 0b11000000, 0b00010000]), raw[4:])

    def test_the_token_is_base64url_without_padding(self):
        token = roxx_norm.encode(full_norm())
        self.assertNotIn('=', token)
        self.assertNotIn('+', token)
        self.assertNotIn('/', token)

    def test_the_name_is_cut_on_a_character_boundary_and_keeps_our_suffix(self):
        name = roxx_norm.cut_name('é' * 300, roxx_norm.NAME_SUFFIX)
        self.assertLessEqual(len(name.encode('utf-8')), roxx_norm.MAX_NAME_BYTES)
        self.assertTrue(name.endswith(roxx_norm.NAME_SUFFIX))
        self.assertEqual(name, roxx_norm.decode(roxx_norm.encode({'name': name}))['name'])

    def test_a_field_the_norm_cannot_hold_is_refused(self):
        for norm in ({'level': 0}, {'level': 201}, {'class': 20}, {'gender': 2},
                     {'capital': [1024, 0, 0, 0, 0, 0]}, {'element': 5},
                     {'name': 'x' * 256}, {'pieces': [[(0, 40000)]] + [[]] * 15},
                     {'ids': [0x10000] + [0] * 15}):
            with self.subTest(norm=norm):
                with self.assertRaises(ValueError):
                    roxx_norm.encode(norm)


class TheTokenComesBackTheSameTests(SimpleTestCase):

    def test_random_builds_come_back_field_for_field(self):
        for seed in range(200):
            norm = random_norm(seed)
            with self.subTest(seed=seed):
                back = roxx_norm.decode(roxx_norm.encode(norm))
                expected = dict(roxx_norm.empty(), **norm)
                if not expected['name'].strip():
                    expected['name'] = ''
                if not expected['element']:
                    expected['potion'] = 1
                self.assertEqual(expected, back)

    def test_an_unknown_tag_stops_the_reading_and_keeps_what_came_before(self):
        raw = roxx_norm.raw_bytes(roxx_norm.encode({'level': 50, 'name': 'Avant'}))
        token = roxx_norm._b64url(raw[:4] + bytes([0x09, 7, 5]) + raw[4:])
        back = roxx_norm.decode(token)
        self.assertEqual(50, back['level'])
        self.assertEqual('', back['name'])

    def test_every_class_number_names_one_of_our_classes_and_back(self):
        for index in range(20):
            with self.subTest(index=index):
                name = roxx_norm.class_name(index)
                self.assertIn(name, CLASS_TO_BREED)
                self.assertEqual(index, roxx_norm.class_index(name))
        self.assertEqual(7, roxx_norm.class_index('Iop'))
        self.assertEqual(0, roxx_norm.class_index('Feca'))

    def test_every_stat_index_has_our_key_but_the_one_we_lack(self):
        missing = [code for index, code in enumerate(roxx_norm.STATS)
                   if roxx_norm.stat_key(index) is None]
        self.assertEqual(['deg'], missing)

    def test_base_points_turn_into_capital_and_back(self):
        for version, char_class in (('dofus3', 'Iop'), ('dofus3', 'Sacrier'), ('touch', 'Cra')):
            caps = get_soft_caps_for(version, char_class)
            for key in roxx_norm.characteristic_keys():
                for base in range(0, 400, 7):
                    with self.subTest(version=version, key=key, base=base):
                        capital = roxx_norm.capital_for(base, caps[key])
                        self.assertEqual(base, roxx_norm.base_for(capital, caps[key]))


class ADamagedTokenNeverCrashesTests(SimpleTestCase):

    def test_every_cut_of_a_token_decodes_or_is_refused(self):
        token = roxx_norm.encode(full_norm())
        refused = 0
        for end in range(len(token) + 1):
            try:
                roxx_norm.decode(token[:end])
            except ValueError:
                refused += 1
        self.assertGreater(refused, len(token) // 2)

    def test_random_bytes_after_the_version_decode_or_are_refused(self):
        pick = random.Random(7)
        for _ in range(500):
            raw = bytes([1] + [pick.randrange(256) for _ in range(pick.randint(0, 60))])
            try:
                roxx_norm.decode(roxx_norm._b64url(raw))
            except ValueError:
                pass

    def test_text_that_is_not_a_token_is_refused(self):
        for text in ('', '!!!', 'Ag', 'é', None, 12, 'A' * (roxx_norm.MAX_TOKEN_LENGTH + 1)):
            with self.subTest(text=text):
                self.assertFalse(roxx_norm.is_token(text))
                with self.assertRaises(ValueError):
                    roxx_norm.decode(text)
