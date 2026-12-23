# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A message with two builds gives the first one alone, and the import page says the second was left out."""

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata.text_build_import import read_items

FIRST = ['Coiffe du Bouftou', 'Cape Bouffante', 'Amulette du Bouftou', 'Gelano', 'Kloume']
SECOND = ['Coiffe du Prespic', 'Cape du Prespic', 'Amulette du Tofu', 'Anneau du Prespic']


def _names(read):
    return [piece['name'] for piece in read['matched']]


class TwoBuildsInOneTextTests(SimpleTestCase):

    def _read(self, text):
        return read_items(text, 'dofus3', 'fr')

    def test_the_second_build_of_a_message_is_left_out(self):
        for between in ('\n\n', '\nMode PvP :\n', '\n\nMode PvP :\n'):
            with self.subTest(between=between):
                read = self._read('\n'.join(FIRST) + between + '\n'.join(SECOND))
                self.assertEqual((FIRST, True), (_names(read), read['second_build']))
                self.assertEqual(len(FIRST), len(read['item_ids']))

    def test_a_second_copied_build_keeps_the_points_of_the_first(self):
        text = ('Un - Iop niv. 200 - Dofus 3\n\n%s\n\nPoints: Force 300\n\n'
                'Deux - Cra niv. 100 - Dofus 3\n\n%s\n\nPoints: Agilité 200\n')
        read = self._read(text % (FIRST[0], SECOND[1]))
        self.assertEqual(([FIRST[0]], True, 'Iop', 200, {'Strength': 300}), (
            _names(read), read['second_build'], read['char_class'], read['char_level'],
            read['base_points']))

    def test_a_list_of_names_with_levels_is_not_a_second_build(self):
        lines = '- Gelano niv. 60\n- Kloume niv. 60\n- Coiffe du Bouftou niv. 20\n'
        names = ['Gelano', 'Kloume', 'Coiffe du Bouftou']
        for header, char_class in (('Un - Cra niv. 200\n', 'Cra'), ('', None)):
            with self.subTest(header=header):
                read = self._read(header + lines)
                self.assertEqual((names, False, char_class, []), (
                    _names(read), read['second_build'], read['char_class'], read['ignored']))

    def test_one_piece_under_the_heading_of_another_build_is_left_out(self):
        for heading in ('Mode PvP :', 'Stuff terre :', 'Cra 200 :'):
            with self.subTest(heading):
                read = self._read('Mon stuff Iop :\n%s\n\n%s\n%s' % (
                    '\n'.join(FIRST), heading, SECOND[0]))
                self.assertEqual((FIRST, True), (_names(read), read['second_build']))

    def test_headings_over_parts_of_one_build_leave_it_whole(self):
        read = self._read('Stuff :\n%s\n\nPvP :\nGelano\nKloume' % '\n'.join(FIRST[:3]))
        self.assertEqual((5, False), (len(read['matched']), read['second_build']))

    def test_one_build_in_blocks_is_read_whole(self):
        blocks = '\n\n'.join((FIRST[0], FIRST[1] + '\n' + FIRST[2], 'Anneaux :\nGelano\nGelano', 'Kloume'))
        read = self._read(blocks)
        self.assertEqual((5, False), (len(read['matched']), read['second_build']))

    def test_a_spare_piece_after_a_gap_is_not_a_second_build(self):
        read = self._read('\n'.join(FIRST) + '\n\nSinon :\n' + SECOND[0])
        self.assertEqual((FIRST + SECOND[:1], False), (_names(read), read['second_build']))


class ThePageSaysSoTests(TestCase):

    def test_the_preview_names_the_second_build_only_when_there_is_one(self):
        self.addCleanup(cache.clear)
        for text, said in (('\n'.join(FIRST) + '\n\n' + '\n'.join(SECOND), True),
                           ('\n'.join(FIRST), False)):
            cache.clear()
            page = self.client.post('/import/text/', {'text': text}, HTTP_ACCEPT_LANGUAGE='fr')
            self.assertEqual(said, 'id="import-second-build"' in page.content.decode('utf-8'))
