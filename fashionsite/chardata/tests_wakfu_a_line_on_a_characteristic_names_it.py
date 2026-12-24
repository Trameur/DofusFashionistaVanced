# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A line the client words by the number of a characteristic is shown with its name."""
import contextlib
import os
import re

from django.test import SimpleTestCase

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text
from chardata import wakfu_spells_data as spells

ARMOR_RECEIVED = {'en': '-30% Armor received', 'fr': '-30 % Armure re\xe7ue',
                  'es': '-30% de armadura recibida', 'pt': '-30% de armadura recebida'}
REGENERATING_COLLISIONS, SUPPORT_COLLISIONS = 7106, 7103
BARE = re.compile(r'\W*[\d.,]+%? \d+\s*|.*--\d.*')


class ALineOnACharacteristicNamesItTests(SimpleTestCase):
    def setUp(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')

    def test_the_game_words_it_as_it_words_the_same_line_elsewhere(self):
        with contextlib.closing(data.connect()) as conn:
            for language, wanted in ARMOR_RECEIVED.items():
                source = wakfu_game_text.TextSource(conn, language)
                lines = wakfu_game_text.effect_lines(source, wakfu_game_text.effects_of_container(
                    conn, 'SPELL', REGENERATING_COLLISIONS), 245)
                self.assertEqual(wanted, lines[-1].text)

    def test_the_page_of_a_class_keeps_the_unit_and_one_minus_sign(self):
        for language, wanted in ARMOR_RECEIVED.items():
            held = spells.index(language).spells
            self.assertEqual(wanted, held[REGENERATING_COLLISIONS].lines[-1])
            self.assertTrue(held[SUPPORT_COLLISIONS].lines[-1].startswith('-30'))
            self.assertEqual({}, {ident: line for ident, one in held.items()
                                  for line in one.lines if BARE.fullmatch(line)})
