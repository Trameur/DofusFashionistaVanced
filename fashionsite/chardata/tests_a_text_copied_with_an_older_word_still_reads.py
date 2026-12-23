# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Texts copied from the site stay readable once a translation changes one of their words."""

from django.test import SimpleTestCase

from chardata.inventory_view import _ocr_normalize, _ocr_stat_lexicon
from fashionistapulp.structure import get_structure

OLDER_ROLLS = (('% danos corpo a corpo', 'permedam'), ('% danos distância', 'perrandam'),
               ('% danos feitiços', 'perspedam'), ('% danos armas', 'perweadam'))


class OlderWordsTests(SimpleTestCase):

    def test_the_older_portuguese_roll_names_still_name_their_stat(self):
        words = _ocr_stat_lexicon(get_structure('dofus3'))['pt']
        for name, key in OLDER_ROLLS:
            with self.subTest(name=name):
                self.assertEqual(key, words.get(_ocr_normalize(name)))
