# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A first line such as "Sacrieur terre 200" gives the class and the level, and never takes the place of an item."""

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import text_build_import
from chardata.text_build_import import read_items
from chardata.text_build_title import SHORT_NAMES
from fashionistapulp.structure import get_current_game_version, get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'touchbeta', 'retro', 'retrobeta')
PIECES = ['Coiffe du Bouftou', 'Gelano']


def _reader(version):
    structure = get_structure(version)
    pool, index = text_build_import._pool(structure, 'fr')
    return structure, text_build_import._Lecteur(structure, version, pool, index, 'fr')


class ATitleGivesTheClassAndTheLevelTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, get_current_game_version())
        set_current_game_version('dofus3')

    def _read(self, title, version='dofus3', after=''):
        set_current_game_version(version)
        return read_items('\n'.join([title] + PIECES) + after, version, 'fr')

    def _check(self, title, expected, unread=(), version='dofus3'):
        with self.subTest(title=title, version=version):
            read = self._read(title, version)
            self.assertEqual((expected, PIECES, list(unread)), (
                (read['char_class'], read['char_level']),
                [piece['name'] for piece in read['matched']], read['ignored']))

    def test_in_any_order_and_in_five_languages(self):
        for title, expected in (
                ('Sacrieur terre 200', ('Sacrier', 200)), ('200 Cra feu pvp', ('Cra', 200)),
                ('PvM - Sram air - niv. 120', ('Sram', 120)), ('Iop force 199', ('Iop', 199)),
                ('Cra earth lvl200', ('Cra', 200)), ('Masqueraider water level 175 tank', ('Masqueraider', 175)),
                ('Yopuka tierra nvl 200', ('Iop', 200)), ('Sacrógrito água nv 90', ('Sacrier', 90)),
                ('Halsabschneider Luft Stufe 60', ('Rogue', 60)), ('Ouginak terre/feu', ('Ouginak', None)),
                ('Sadi eau 200', ('Sadida', 200)), ('Sacrieur - terre niv. 200', ('Sacrier', 200))):
            self._check(title, expected)

    def test_a_number_that_is_no_level_is_listed_and_gives_none(self):
        for title in ('Cra terre 0', 'Cra terre 201', 'Cra 100 200'):
            self._check(title, ('Cra', None), [title])

    def test_two_classes_or_another_word_give_none(self):
        for title in ('Cra Iop 200', 'Qzzxj Cra 200'):
            self._check(title, (None, None), [title])

    def test_the_class_exists_in_the_version(self):
        self._check('Roublard air 200', (None, None), ['Roublard air 200'], 'retro')
        self._check('Sacrieur air 200', ('Sacrier', 200), (), 'retro')

    def test_a_short_name_that_an_item_carries_is_not_read(self):
        self._check('Eni feu 200', (None, None), ['Eni feu 200'])

    def test_our_own_header_wins(self):
        read = self._read('Iop terre 100\nUn - Cra niv. 200 - Dofus 3')
        self.assertEqual(('Cra', 200, []), (read['char_class'], read['char_level'], read['ignored']))

    def test_a_title_after_the_pieces_starts_no_second_build(self):
        read = self._read('Cra feu 200', after='\nIop terre 100\nKloume')
        self.assertEqual(('Cra', 200, PIECES + ['Kloume'], False), (
            read['char_class'], read['char_level'],
            [piece['name'] for piece in read['matched']], read['second_build']))

    def test_a_title_leaves_the_rolls_judged_as_without_a_header(self):
        rolls = '\n+7 Prospection'
        self.assertEqual(self._read('', after=rolls)['refused_rolls'],
                         self._read('Cra feu 200', after=rolls)['refused_rolls'])


class NoNameIsTakenForATitleTests(SimpleTestCase):

    def test_every_item_and_set_name_of_every_version(self):
        self.addCleanup(set_current_game_version, get_current_game_version())
        for version in VERSIONS:
            set_current_game_version(version)
            structure, reader = _reader(version)
            names = {structure.get_item_name_in_language(item, language)
                     for item in structure.get_available_items_list()
                     for language in text_build_import.LANGUES}
            for one in structure.get_sets_list():
                names.update(one.localized_names.values())
            names -= {None, ''}
            self.assertGreater(len(names), 10000, version)
            self.assertEqual([], [name for name in names
                                  if reader.titre(name) or reader.titre(name + ' niv. 200')], version)

    def test_a_short_name_is_no_full_name_and_no_filler(self):
        from chardata.text_build_title import _FILLERS
        self.assertEqual(set(), set(SHORT_NAMES) & (_FILLERS | set(text_build_import._CLASSE_PAR_NOM)))
        self.assertLessEqual(set(SHORT_NAMES.values()), set(text_build_import._CLASSE_PAR_NOM.values()))


class ThePageProposesThemTests(TestCase):

    def test_the_class_is_selected_and_the_level_filled(self):
        self.addCleanup(cache.clear)
        cache.clear()
        page = self.client.post('/import/text/', {'text': 'Sacrieur terre 150\n' + '\n'.join(PIECES)},
                                HTTP_ACCEPT_LANGUAGE='fr').content.decode('utf-8')
        self.assertRegex(page, r'<option(?=[^>]*\bselected)[^>]*value="?Sacrier\b')
        self.assertRegex(page, r'<input(?=[^>]*name="?level\b)[^>]*value="?150\b')
        self.assertNotIn('Sacrieur terre 150</li>', page)
