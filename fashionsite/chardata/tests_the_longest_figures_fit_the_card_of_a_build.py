# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The longest grouped figures stay inside their tile on the card of a build, at every size and in every language."""
from unittest import mock

from django.test import SimpleTestCase
from django.utils import translation

from chardata import build_card


def _stat(key, value):
    return {'key': key, 'label': key, 'value': value, 'icon': None}


FACTS = {
    'name': 'Iop', 'class_name': 'Iop', 'level_line': 'lvl 200', 'version': 'Dofus 3', 'avatar': None,
    'elements': [], 'best_turn': 123456, 'best_turn_at_least': True, 'best_turn_label': 'Best turn',
    'gear': [None] * 10, 'second': [None] * 6,
    'core': [_stat('ap', 12), _stat('mp', 6), _stat('range', 6), _stat('hp', 12888)],
    'characteristics': [_stat(key, 12888) for key in build_card.ELEMENTS],
    'main': _stat('str', 12888), 'damage': _stat('earthdam', 12888),
    'resists': [_stat(key, -1000) for key in ('neutresper', 'earthresper', 'fireresper',
                                              'waterresper', 'airresper')],
    'author': '', 'by': 'by', 'supporter': False, 'supporter_label': 'Supporter',
}


class LongFigureTests(SimpleTestCase):

    def _written(self, size):
        written, tiles = [], []
        text, tile = build_card.draw_text, build_card.ImageDraw.ImageDraw.rounded_rectangle

        def spy_text(draw, x, baseline, value, face, points, fill, anchor='left'):
            wide = build_card.text_width(value, face, points)
            left = x - {'left': 0, 'center': wide / 2, 'right': wide}[anchor]
            if face == 'num':
                written.append((value, left, left + wide, baseline))
            return text(draw, x, baseline, value, face, points, fill, anchor=anchor)

        def spy_tile(draw, box, *args, **kwargs):
            tiles.append(box)
            return tile(draw, box, *args, **kwargs)
        with mock.patch.object(build_card, 'draw_text', side_effect=spy_text), \
                mock.patch.object(build_card.ImageDraw.ImageDraw, 'rounded_rectangle', spy_tile):
            build_card._DRAWERS[size](FACTS)
        return written, tiles

    def test_no_figure_leaves_its_tile_or_the_card(self):
        for language in ('en', 'fr', 'de', 'es', 'pt'):
            for size in build_card.SIZES:
                with self.subTest(language=language, size=size), translation.override(language):
                    written, tiles = self._written(size)
                    grouped = build_card.number(12888)
                    self.assertIn(grouped, [value for value, *_ in written])
                    for value, left, right, baseline in written:
                        if value == build_card._turn_text(FACTS):
                            self.assertGreaterEqual(left, 3)
                            self.assertLessEqual(right, build_card.SIZES[size][0] - 3)
                            continue
                        self.assertTrue(any(box[0] <= left and right <= box[2] and box[1] <= baseline <= box[3]
                                            and box[3] - box[1] < 80 for box in tiles),
                                        '%s leaves its tile' % value)

    def test_the_mark_of_each_language_is_drawn_and_not_dropped(self):
        for language in ('en', 'fr', 'de', 'es', 'pt'):
            with self.subTest(language=language), translation.override(language):
                figure = build_card.number(12888)
                self.assertEqual(6, len(figure))
                self.assertEqual(figure, build_card.drawable(figure, 'num'))
