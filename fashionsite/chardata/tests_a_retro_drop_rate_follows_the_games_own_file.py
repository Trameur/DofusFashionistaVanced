# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Solomonk lists the Retro drops, and Ankama's monsterdrops has the last word on a rate."""
import contextlib
import io
import sqlite3
import sys
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from fashionistapulp.fashionista_config import get_items_db_path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import get_monsters_retro as drops  # noqa: E402


def _row(monster, rate):
    return {'monster_ankama_id': monster, 'names': {}, 'rates': [rate]}


class TheLangRateReplacesSolomonksTests(SimpleTestCase):

    def test_only_a_rate_the_lang_gives_otherwise_changes(self):
        index = {'10162': [_row(121, 7.6923076923077)], '694': [_row(121, 0.02), _row(5, 0.01)],
                 '301': [_row(805, 10.0)], '333': [_row(177, 4.0)]}
        lang = {(10162, 121): {'t': [100.0] * 5, 'sr': 10}, (694, 121): {'t': [0.0200000001]},
                (694, 5): {'t': [0.5]}, (333, 177): {'t': [0.0]}, (1, 1): {'t': [3.0]}}
        self.assertEqual([(10162, 121, 7.6923076923077, 10.0), (694, 5, 0.01, 0.5)],
                         drops.take_lang_rates(index, lang))
        self.assertEqual({'10162': [_row(121, 10.0)], '694': [_row(5, 0.5), _row(121, 0.02)],
                          '301': [_row(805, 10.0)], '333': [_row(177, 4.0)]}, index)

    def test_a_lang_that_does_not_answer_leaves_the_rates_and_says_so(self):
        index = {'10162': [_row(121, 7.5)]}
        output = io.StringIO()
        with mock.patch.object(drops, '_ankama_lang_root', side_effect=OSError('down')), \
                contextlib.redirect_stdout(output):
            drops.correct_from_main_lang(index)
        self.assertEqual({'10162': [_row(121, 7.5)]}, index)
        self.assertIn("every rate is Solomonk's", output.getvalue())

    def test_the_minotoror_shield_drops_alike_on_retro_and_its_beta(self):
        for version in ('retro', 'retrobeta'):
            with self.subTest(version=version), \
                    contextlib.closing(sqlite3.connect(get_items_db_path(version))) as conn:
                self.assertEqual([(10.0,)], conn.execute(
                    'SELECT d.rate FROM item_drops d JOIN items i ON i.id = d.item '
                    'WHERE i.ankama_id = 10162 AND d.monster_ankama_id = 121').fetchall())


class ALongReadShowsItsProgressTests(SimpleTestCase):

    def test_each_language_says_when_it_starts_how_far_it_is_and_when_it_ends(self):
        pages = [{'html': 'x', 'offset': (n + 1) * 10} for n in range(drops.PROGRESS_PAGES)]
        pages.append({'html': 'x', 'offset': None})
        cards = [[(n, 'm', [])] for n in range(len(pages))]
        output = io.StringIO()
        with mock.patch.object(drops, '_http_get_json', side_effect=pages), \
                mock.patch.object(drops, '_parse_cards', side_effect=cards), \
                contextlib.redirect_stdout(output):
            self.assertEqual(len(pages), len(drops._fetch_language('fr', 0, 400)))
        lines = output.getvalue().splitlines()
        self.assertEqual(3, len(lines), lines)
        self.assertIn('asking', lines[0])
        self.assertIn('%d requests' % drops.PROGRESS_PAGES, lines[1])
        self.assertIn('done, %d requests' % len(pages), lines[2])
