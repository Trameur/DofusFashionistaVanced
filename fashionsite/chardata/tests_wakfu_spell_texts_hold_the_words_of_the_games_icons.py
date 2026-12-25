import collections
import json
import os
import re
import sqlite3
import sys

from django.conf import settings
from django.test import SimpleTestCase

from chardata import wakfu_game_text, wakfu_spells_data
from fashionistapulp.fashionista_config import get_items_db_path

ROOT = os.path.dirname(settings.BASE_DIR)
sys.path.insert(0, os.path.join(ROOT, 'itemscraper'))
import wakfu_spell_words  # noqa: E402

LANGUAGES = ('fr', 'en', 'es', 'pt')


class TheWordsGoBackWhereTheIconsStoodTests(SimpleTestCase):

    MARK, END = wakfu_game_text.WORD_MARKS

    def completed(self, text, client, colon=False):
        return wakfu_spell_words.completed(
            text, client.replace('[', self.MARK).replace(']', self.END), {}, colon)

    def test_a_word_goes_back_before_the_text_it_stood_before(self):
        text, left = self.completed('Healing: 99 On a mine', '[Ally] Healing: 99 On a mine')
        self.assertEqual(('Ally Healing: 99 On a mine', 0), (text, len(left)))

    def test_a_line_of_the_client_starts_a_line(self):
        text, _left = self.completed('Damage: 12 Otherwise: - Healing: 5 Weak Point',
                                     'Damage: 12\nOtherwise:\n\u2022 Healing: 5\n[Caster] Weak Point')
        self.assertEqual('Damage: 12\nOtherwise:\n- Healing: 5\nCaster Weak Point', text)
        self.assertEqual(('Damage: 12', 'Otherwise:', 'Healing: 5', 'Caster Weak Point'),
                         wakfu_spells_data.text_lines(text))

    def test_a_word_at_the_end_of_a_line_stays_on_it(self):
        text, _left = self.completed('Places a cannot move',
                                     'Places a [Cataclysm]\n[Caster] cannot move')
        self.assertEqual('Places a Cataclysm\nCaster cannot move', text)

    def test_a_glyph_icon_beside_its_name_leaves_the_name(self):
        for icon, name in (('Glyph', 'Burning Glyph'), ('Glyphe', 'Glyphe enflamm\xe9')):
            with self.subTest(name=name):
                text, _left = self.completed('Empty cell: (Lvl. 175)',
                                             'Empty cell: [%s] [%s] (Lvl. 175)' % (icon, name))
                self.assertEqual('Empty cell: %s (Lvl. 175)' % name, text)

    def test_a_text_without_icons_stays_as_it_is(self):
        text, left = self.completed('Damage: 12', 'Damage: 12')
        self.assertEqual(('Damage: 12', 0), (text, len(left)))


class TheLinesOfAClassSpellTests(SimpleTestCase):

    LEFTOVER = re.compile(r'\||\[|\]|\d\s*\*\s*\d|#\d|\{|\}|\(\+?0?\)')

    def setUp(self):
        path = get_items_db_path('wakfu')
        if not os.path.exists(path):
            self.skipTest('no items_wakfu.db')
        self.conn = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
        self.addCleanup(self.conn.close)

    def lines(self, language, spell):
        effects = wakfu_game_text.effects_of_container(self.conn, 'SPELL', spell)
        return [line.text for line in wakfu_game_text.effect_lines(
            wakfu_game_text.TextSource(self.conn, language), effects, 245)]

    def test_no_line_shows_a_formula_or_an_empty_figure(self):
        spells = [row[0] for row in self.conn.execute('SELECT id FROM spells')]
        for language in LANGUAGES:
            wrong = [(spell, line) for spell in spells for line in self.lines(language, spell)
                     if self.LEFTOVER.search(line)]
            self.assertEqual([], wrong)

    def test_a_share_of_the_level_shows_its_value(self):
        self.assertIn('(+735)', ' '.join(self.lines('en', 7005)))

    def test_the_sentence_of_an_icon_is_not_put_inside_another(self):
        self.assertIn("4% of the target's missing HP", ' '.join(self.lines('en', 7005)))


class TheStoredSpellTextsTests(SimpleTestCase):

    def setUp(self):
        path = get_items_db_path('wakfu')
        if not os.path.exists(path):
            self.skipTest('no items_wakfu.db')
        self.conn = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
        self.addCleanup(self.conn.close)
        self.rows = self.conn.execute(
            'SELECT spell, language, normal, critical, shown, shown_critical FROM spell_text'
            " WHERE language != 'de'").fetchall()
        if not self.rows:
            self.skipTest('no spell text')

    @staticmethod
    def words(text):
        return collections.Counter(re.findall(r'\w+', re.sub(r'\d+', '0', text or '')))

    @staticmethod
    def agreed(lost, gained):
        """Whether each lost word is the singular of a gained one, "de" being the "d'" of
        "d'Invocation"."""
        singular = {'Invocations': 'Invocation', 'Invocaciones': 'Invocaci\xf3n',
                    'Invoca\xe7\xf5es': 'Invoca\xe7\xe3o', 'd': 'de'}
        return not lost - collections.Counter({singular.get(one, one): times
                                               for one, times in gained.items()})

    def test_every_language_gains_words_and_loses_none_of_the_harvest(self):
        gained = collections.Counter()
        lost = []
        for spell, language, normal, critical, shown, shown_critical in self.rows:
            for before, after in ((normal, shown), (critical, shown_critical)):
                want, have = self.words(before), self.words(after)
                if not self.agreed(want - have, have - want):
                    lost.append((spell, language, sorted(want - have)))
                gained[language] += have != want
        self.assertEqual([], lost)
        self.assertEqual(set(LANGUAGES), set(gained))
        for language in LANGUAGES:
            self.assertGreater(gained[language], 300)

    def test_no_text_shows_a_mark_of_the_renderer_or_an_empty_bonus(self):
        marks = wakfu_game_text.WORD_MARKS + wakfu_game_text.LEVEL_MARKS
        for spell, language, _normal, _critical, *shown in self.rows:
            for text in shown:
                self.assertFalse([one for one in marks if one in (text or '')],
                                 (spell, language))
                self.assertNotIn('(+0)', text or '', (spell, language))

    def test_the_turn_still_reads_the_harvest(self):
        folder = os.path.join(ROOT, 'itemscraper', 'wakfu_raw')
        version = self.conn.execute(
            "SELECT version FROM data_version").fetchone()
        path = os.path.join(folder, version[0], 'spells_fr.json') if version else ''
        if not os.path.exists(path):
            self.skipTest('no French harvest')
        with open(path, encoding='utf-8') as handle:
            pages = json.load(handle)
        for spell, language, normal, _critical, _shown, _shown_critical in self.rows:
            if language == 'fr':
                self.assertEqual(pages[str(spell)]['levels']['245']['normal'], normal)
