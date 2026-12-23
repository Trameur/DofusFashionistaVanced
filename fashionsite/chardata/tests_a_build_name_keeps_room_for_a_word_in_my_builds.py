# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, stylesheet


class TheNameColumnOfMyBuildsTest(SimpleTestCase):

    def test_the_column_is_never_narrower_than_a_long_word(self):
        width = declared(stylesheet('forms.css'), '.load-project-line > td:nth-child(3) > div', 'min-width')
        self.assertIsNotNone(width)
        self.assertGreaterEqual(int(width[0].replace('px', '')), 76)
