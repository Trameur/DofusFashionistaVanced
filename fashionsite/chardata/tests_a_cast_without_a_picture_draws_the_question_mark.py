"""A cast of the best turn whose spell has no picture of its own draws the question mark the spell list draws, not a broken picture."""
import os
import re

from django.contrib.staticfiles import finders
from django.template.loader import get_template
from django.test import SimpleTestCase
from PIL import Image

from chardata.image_store import RETRO_PLACEHOLDER


def _luminance(colour):
    red, green, blue = (part / 255 / 12.92 if part <= 10 else ((part / 255 + 0.055) / 1.055) ** 2.4
                        for part in colour[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(one, other):
    return (max(one, other) + 0.05) / (min(one, other) + 0.05)


class ACastWithoutAPictureTests(SimpleTestCase):

    def setUp(self):
        with open(get_template('chardata/spells.html').origin.name, encoding='utf-8') as handle:
            self.page = handle.read()

    def test_the_mark_stands_out_on_a_white_and_on_a_near_black_page(self):
        path = finders.find('chardata/QuestionMark-missing.png')
        with Image.open(path) as picture:
            colours = [colour for _count, colour in picture.convert('RGBA').getcolors(1 << 16)
                       if colour[3] == 255]
        darkest, lightest = (pick(_luminance(colour) for colour in colours) for pick in (min, max))
        for page in ((255, 255, 255), (13, 17, 23), (51, 51, 51)):
            with self.subTest(page=page):
                self.assertGreaterEqual(max(_contrast(_luminance(page), darkest),
                                            _contrast(_luminance(page), lightest)), 3)
        self.assertGreaterEqual(_contrast(darkest, lightest), 4.5)

    def test_no_page_falls_back_to_the_dark_mark(self):
        folder = os.path.dirname(get_template('chardata/spells.html').origin.name)
        found = []
        for name in sorted(os.listdir(folder)):
            if name.endswith('.html'):
                with open(os.path.join(folder, name), encoding='utf-8') as handle:
                    if 'QuestionMark-lighttheme' in handle.read():
                        found.append(name)
        self.assertEqual([], found)
        self.assertEqual('chardata/QuestionMark-missing.png', RETRO_PLACEHOLDER)

    def test_the_cast_the_server_draws_falls_back(self):
        images = re.findall(r'<img class="best-combo-icon"[^\n]*', self.page)
        self.assertEqual(1, len(images))
        self.assertIn("onerror=\"this.onerror=null;this.src='{% static 'chardata/QuestionMark-missing.png' %}'\"",
                      images[0])

    def test_the_casts_the_page_draws_fall_back_before_they_load(self):
        pieces = self.page.split("$(\"<img class='best-combo-icon'>\")")[1:]
        self.assertEqual(2, len(pieces))
        for piece in pieces:
            chain = piece[:piece.index('appendTo')]
            self.assertLess(chain.index(".one('error', drawMissingIcon)"), chain.index("'src'"))
