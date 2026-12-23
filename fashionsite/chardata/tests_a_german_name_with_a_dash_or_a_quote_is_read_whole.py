# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A pasted line reads an item name that holds a dash after a leading word, and a name that ends with a quote after a bullet."""
from django.test import SimpleTestCase

from chardata.text_build_import import read_items
from fashionistapulp.structure import set_current_game_version


class NamesThatHoldADashOrEndWithAQuoteTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def read(self, version, text):
        set_current_game_version(version)
        build = read_items(text, version, 'de')
        return ([(piece['name'], piece['approximate']) for piece in build['matched']], build['ignored'])

    def test_a_name_that_holds_a_dash_after_a_word(self):
        for line in ('1x King Ping - Krone', 'Set: King Ping - Krone', 'Mein Hut: King Ping - Krone (200)'):
            with self.subTest(line=line):
                self.assertEqual(([('King Ping - Krone', False)], []), self.read('dofus3', line))

    def test_two_such_names_on_a_line(self):
        self.assertEqual(([('King Ping - Krone', False), ('Black Wab - Gürtel', False), ('Gelano', False)], []),
                         self.read('dofus3', 'Set: King Ping - Krone - Black Wab - Gürtel - Gelano'))

    def test_a_dash_between_two_items_still_cuts(self):
        self.assertEqual(([('Gelano', False), ('King Ping - Krone', False)], []),
                         self.read('dofus3', 'Gelano - King Ping - Krone'))

    def test_a_name_that_ends_with_a_quote(self):
        for version in ('retro', 'touch'):
            for line in ("Axt Hi'Ohm'", "- Axt Hi'Ohm'", "- Axt Hi'Ohm' (60),"):
                with self.subTest(version=version, line=line):
                    self.assertEqual(([("Axt Hi'Ohm'", False)], []), self.read(version, line))
