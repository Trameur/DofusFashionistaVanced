# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A pasted "Hat: Name (lvl 20) | TRA +4 Water Damage" keeps its exo and rune, and the lines on the character are read."""

from django.test import SimpleTestCase

from chardata.char_blobs import read_char_blob
from chardata.complete_build_fixtures import CompleteBuildTestCase
from chardata.models import Char, CharBaseStats
from chardata.text_build_import import read_items
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.model import readable_transcendence_runes
from fashionistapulp.structure import get_structure

EVERYWHERE = {name: 100 for name, _key in STATS_NAMES}

TEXT = """Water Bellaphone, level 110, Optimised
AP 9 / MP 6 / Range 2 / Vitality 700 / Power 80
Scrolls: 100 in every characteristic

Ring: Gelano (lvl 60) | Exo MP
Hat: Gobball Headgear (lvl 20) | TRA +4 Water Damage
Cloak: Gobball Cape (lvl 20) | Exo Range
Boots: Gobball Boots (lvl 20) | Transcendence +4 Water Damage
Shield: Gobball Shield (lvl 20) | Exo AP
Mount: Ivory and Crimson Dragoturkey (lvl 60)
Dofus: Crimson (lvl 100)

Stat points: Vitality 2, Chance 281
Best turn: 1,903 damage"""

PIECES = ['Gelano', 'Gobball Headgear', 'Gobball Cape', 'Gobball Boots', 'Gobball Shield',
          'Ivory and Crimson Dragoturkey', 'Crimson Dofus']


def _rune(version, key, bonus):
    return next(rune['id'] for rune in readable_transcendence_runes(version)
                if (rune['stat_key'], rune['bonus']) == (key, bonus))


def _exos(read, version):
    structure = get_structure(version)
    return {structure.get_item_name_in_language(structure.get_item_by_id(item_id), 'en'):
            {structure.get_stat_by_id(stat).key: value for stat, value in stats.items()}
            for item_id, stats in read['overrides'].items()}


class TheWholeBuildTests(CompleteBuildTestCase):

    def test_the_text_is_read_whole(self):
        for version in ('dofus3', 'beta'):
            for language in ('en', 'pt'):
                with self.subTest(version=version, language=language):
                    read = read_items(TEXT, version, language)
                    self.assertEqual(PIECES, [piece['name'] for piece in read['matched']])
                    self.assertEqual(('Bellaphone', 110), (read['char_class'], read['char_level']))
                    self.assertEqual(({'Vitality': 2, 'Chance': 281}, EVERYWHERE),
                                     (read['base_points'], read['base_scrolled']))
                    self.assertEqual({'Gelano': {'mp': 1}, 'Gobball Cape': {'range': 1},
                                      'Gobball Shield': {'ap': 1}}, _exos(read, version))
                    rune = _rune(version, 'waterdam', 4)
                    self.assertEqual([(read['item_ids'][1], rune), (read['item_ids'][3], rune)],
                                     read['transcendences'])
                    self.assertEqual(([], [], 0), (read['ignored'], read['refused_rolls'],
                                                   read['orphan_rolls']))

    def test_the_created_build_carries_it_and_its_own_text_gives_it_back(self):
        preview, char = self.paste('dofus3', TEXT)
        self.assertEqual([], preview.context['ignored'])
        self.assertEqual(('Bellaphone', 110), (char.char_class, char.level))
        stats = {row.stat: (row.total_value - row.scrolled_value, row.scrolled_value)
                 for row in CharBaseStats.objects.filter(char=char)}
        self.assertEqual({name: ({'Vitality': 2, 'Chance': 281}.get(name, 0), 100) for name in EVERYWHERE},
                         {name: stats[name] for name in EVERYWHERE})
        self.assertEqual(2, len(self._runes(char)))
        Char.objects.filter(id=char.id).update(link_shared=False)
        page = self.client.get('/solution/%d/' % char.id, HTTP_ACCEPT_LANGUAGE='en')
        again = read_items(page.context['share_text'], 'dofus3', 'en')
        first = read_items(TEXT, 'dofus3', 'en')
        self.assertEqual([], again['ignored'])
        self.assertEqual(sorted(first['item_ids']), sorted(again['item_ids']))
        for key in ('char_class', 'char_level', 'base_points', 'base_scrolled'):
            self.assertEqual(first[key], again[key], key)
        self.assertEqual(sorted(first['transcendences']), sorted(again['transcendences']))
        self.assertEqual(_exos(first, 'dofus3'), {name: {key: value for key, value in stats.items()
                                                         if key in ('ap', 'mp', 'range')}
                                                  for name, stats in _exos(again, 'dofus3').items()
                                                  if name in _exos(first, 'dofus3')})

    def _runes(self, char):
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        return minimal.transcendences


class TheNotesAfterABarTests(SimpleTestCase):

    def _read(self, text, version='dofus3', language='en'):
        return read_items(text, version, language)

    def test_an_exo_alone_belongs_to_the_piece_before_it_in_every_language(self):
        for language, note, key in (('en', 'Exo MP', 'mp'), ('en', 'MP exo', 'mp'), ('fr', 'Exo PM', 'mp'),
                                    ('fr', 'Exo Portée', 'range'), ('es', 'Exo Alcance', 'range'),
                                    ('pt', 'Exo Alcance', 'range'), ('de', 'Exo Reichweite', 'range')):
            with self.subTest(note=note, language=language):
                read = self._read('Gelano | %s' % note, 'dofus3', language)
                self.assertEqual(([{key: 1}], []), (list(_exos(read, 'dofus3').values()), read['ignored']))

    def test_an_exo_goes_to_its_own_piece_of_a_line(self):
        read = self._read('Gelano | Exo MP | Gobball Cape | Exo Range')
        self.assertEqual({'Gelano': {'mp': 1}, 'Gobball Cape': {'range': 1}}, _exos(read, 'dofus3'))

    def test_a_second_exo_or_one_the_piece_cannot_take_is_reported(self):
        self.assertEqual(['Exo Range'], self._read('Gelano | Exo MP | Exo Range')['ignored'])
        self.assertEqual(['Gelano (Exo AP)'], self._read('Gelano | Exo AP')['ignored'])

    def test_a_rune_is_read_by_its_value_or_its_game_name(self):
        for language, note in (('en', 'TRA +4 Water Damage'), ('en', 'Trans. +4 Water Damage'),
                               ('en', 'Pa Tra Water Dam Rune'), ('en', 'Pa Tra Water Dam Rune: +4 Water Damage'),
                               ('fr', 'Transcendance +4 Dommages Eau'), ('fr', 'Rune Pata Do Eau'),
                               ('es', 'Trascendencia +4 Daños de agua'), ('pt', 'TRA +4 Danos de Água'),
                               ('de', 'Transzendenz +4 Wasserschaden'), ('de', 'Pa-Tra-Was-Scha-Rune')):
            for between in (' | ', '\n'):
                with self.subTest(note=note, between=between):
                    read = self._read('Gelano' + between + note, 'dofus3', language)
                    self.assertEqual(([_rune('dofus3', 'waterdam', 4)], []),
                                     ([rune for _item, rune in read['transcendences']], read['ignored']))

    def test_a_rune_the_version_does_not_have_stays_unread(self):
        for version, note in (('dofus3', 'TRA +5 Water Damage'), ('dofus3', 'Pa Tra Water Dam Rune: +6'),
                              ('touch', 'TRA +4 Water Damage'), ('retro', 'TRA +4 Water Damage')):
            with self.subTest(version=version, note=note):
                read = self._read('Gelano | %s' % note, version)
                self.assertEqual((['Gelano'], [note], [], {}), (
                    [piece['name'] for piece in read['matched']], read['ignored'],
                    read['transcendences'], read['overrides']))


class TheLinesOnTheCharacterTests(SimpleTestCase):

    def test_a_title_may_end_with_one_word_of_its_own(self):
        for language, title in (('en', 'Water Bellaphone, level 110, Optimised'),
                                ('fr', 'Bellaphone eau, niveau 110, optimisé'),
                                ('es', 'Bellaphone agua, nivel 110, optimizado'),
                                ('pt', 'Bellaphone água - nível 110 - otimizado'),
                                ('de', 'Wasser Bellaphone, Stufe 110, Optimiert')):
            with self.subTest(title=title):
                read = read_items(title + '\nGelano', 'dofus3', language)
                self.assertEqual(('Bellaphone', 110, []),
                                 (read['char_class'], read['char_level'], read['ignored']))

    def test_a_last_word_that_an_item_holds_is_not_a_title(self):
        read = read_items('Cra, level 60, Gelano', 'dofus3', 'en')
        self.assertEqual((None, ['Gelano']), (read['char_class'], [m['name'] for m in read['matched']]))

    def test_points_are_read_with_any_mark_between_them(self):
        for language, line in (('en', 'Stat points: Vitality 2, Chance 281'), ('en', 'Points: Vitality 2 / Chance 281'),
                               ('fr', 'Points de caractéristiques : 2 Vitalité ; 281 Chance'),
                               ('es', 'Puntos de características: Vitalidad 2, Suerte 281'),
                               ('pt', 'Pontos de atributos: Vitalidade 2, Sorte 281'),
                               ('de', 'Eigenschaftspunkte: Vitalität 2, Glück 281')):
            with self.subTest(line=line):
                read = read_items(line, 'dofus3', language)
                self.assertEqual(({'Vitality': 2, 'Chance': 281}, []), (read['base_points'], read['ignored']))

    def test_scrolls_everywhere_set_the_six(self):
        for language, line in (('en', 'Scrolls: 100 in every characteristic'), ('en', 'Scrolls: all 100'),
                               ('fr', 'Parchotage : 100 partout'), ('es', 'Pergaminos: 100 en todas las características'),
                               ('pt', 'Pergaminhos: 100 em todos os atributos'),
                               ('de', 'Gescrollt: 100 in allen Eigenschaften')):
            with self.subTest(line=line):
                read = read_items(line, 'dofus3', language)
                self.assertEqual((EVERYWHERE, []), (read['base_scrolled'], read['ignored']))

    def test_a_points_or_scrolls_line_that_is_not_read_is_reported(self):
        for line in ('Scrolls: 100', 'Scrolls: soon', 'Points: Chance 281 / Banana 4'):
            with self.subTest(line=line):
                self.assertEqual([line], read_items(line, 'dofus3', 'en')['ignored'])

    def test_the_best_turn_is_no_roll_of_the_last_piece(self):
        for language, line in (('en', 'Best turn: 1,903 damage'), ('fr', 'Meilleur tour : 1 903 dommages'),
                               ('es', 'Mejor turno: 1.903 daños'), ('pt', 'Melhor turno: 1903 danos'),
                               ('de', 'Beste Runde: 1.903 Schaden')):
            with self.subTest(line=line):
                read = read_items('Gelano\n' + line, 'dofus3', language)
                self.assertEqual(([], [], []), (read['matched'][0]['rolls'], read['refused_rolls'], read['ignored']))

    def test_a_line_of_totals_is_not_reported_above_the_pieces(self):
        for language, line in (('en', 'AP 9 / MP 6 / Range 2 / Vitality 700 / Power 80'),
                               ('fr', '9 PA, 6 PM, 2 PO, 700 Vitalité')):
            with self.subTest(line=line):
                self.assertEqual([], read_items(line + '\nGelano', 'dofus3', language)['ignored'])

    def test_the_stats_of_a_piece_on_one_line_are_still_reported(self):
        line = '300 Vitality, 40 Power, 30 Chance'
        self.assertEqual([line], read_items('Gelano\n' + line, 'dofus3', 'en')['ignored'])
        read = read_items('Cra 200\nGelano\nVitality 300', 'dofus3', 'en')
        self.assertEqual(('Cra', ['Vitality 300']), (read['char_class'], read['ignored']))
