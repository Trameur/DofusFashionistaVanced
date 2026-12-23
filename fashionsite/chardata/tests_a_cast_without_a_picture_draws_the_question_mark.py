"""A cast of the best turn whose spell has no picture of its own draws the question mark the spell list draws, not a broken picture."""
import re

from django.contrib.staticfiles import finders
from django.template.loader import get_template
from django.test import SimpleTestCase

from chardata.spells_view import _spell_image_url
from fashionistapulp.given_spells import given_spell_table


class ACastWithoutAPictureTests(SimpleTestCase):

    def setUp(self):
        with open(get_template('chardata/spells.html').origin.name, encoding='utf-8') as handle:
            self.page = handle.read()

    def test_some_given_spells_have_no_picture(self):
        names = {spell['name']['en'] for spell in given_spell_table('dofus3')['spells'].values()}
        missing = {name for name in names
                   if not finders.find(_spell_image_url(name, 'dofus3').partition('/static/')[2])}
        self.assertIn('Blister', missing)

    def test_the_cast_the_server_draws_falls_back(self):
        images = re.findall(r'<img class="best-combo-icon"[^\n]*', self.page)
        self.assertEqual(1, len(images))
        self.assertIn("onerror=\"this.onerror=null;this.src='{% static 'chardata/QuestionMark-lighttheme.png' %}'\"",
                      images[0])

    def test_the_casts_the_page_draws_fall_back_before_they_load(self):
        pieces = self.page.split("$(\"<img class='best-combo-icon'>\")")[1:]
        self.assertEqual(2, len(pieces))
        for piece in pieces:
            chain = piece[:piece.index('appendTo')]
            self.assertLess(chain.index(".one('error', drawMissingIcon)"), chain.index("'src'"))
