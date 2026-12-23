# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.text_build_import import read_items


class ALineOfChatLinksIsReadPieceByPieceTests(SimpleTestCase):

    def _names(self, text, version='dofus3', language='fr'):
        read = read_items(text, version, language)
        return [piece['name'] for piece in read['matched']], read['ignored']

    def test_the_links_of_one_line_are_each_a_piece(self):
        for separator in (' ', '', ', ', ' - ', ' / '):
            with self.subTest(separator=separator):
                line = separator.join('[%s]' % name for name in (
                    'Coiffe du Bouftou', 'Cape Bouffante', 'Amulette du Bouftou'))
                self.assertEqual((['Coiffe du Bouftou', 'Cape Bouffante', 'Amulette du Bouftou'], []),
                                 self._names(line))

    def test_the_name_of_the_speaker_is_not_a_piece(self):
        self.assertEqual((['Coiffe du Bouftou', 'Cape Bouffante'], []),
                         self._names('[21:14] Zed : [Coiffe du Bouftou] [Cape Bouffante]'))

    def test_a_ring_linked_twice_is_two_rings(self):
        self.assertEqual((['Gelano', 'Gelano', 'Coiffe du Bouftou'], []),
                         self._names('[Gelano] [Gelano] [Coiffe du Bouftou]'))

    def test_a_name_that_is_not_a_piece_is_named_alone(self):
        names, ignored = self._names('[Coiffe du Bouftou] [Xyzzy Plugh Quux]')
        self.assertEqual(['Coiffe du Bouftou'], names)
        self.assertEqual(['Xyzzy Plugh Quux'], ignored)

    def test_brackets_that_hold_no_link_change_nothing(self):
        for line in ('Gelano [1/2] [60]', 'Gelano (niv. 60) [2/8]', '[Gelano]'):
            with self.subTest(line=line):
                self.assertEqual(['Gelano'], self._names(line)[0])

    def test_the_other_versions_and_languages(self):
        for version, language, line, names in (
                ('retro', 'fr', '[Coiffe du Bouftou][Cape Bouffante]', 2),
                ('touch', 'en', '[Gobball Headgear] [Gobball Cape]', 2),
                ('dofus3', 'es', '[Collar del Minotot] [Pulsera del Minotot]', 2)):
            with self.subTest(version=version, language=language):
                self.assertEqual(names, len(self._names(line, version, language)[0]))
