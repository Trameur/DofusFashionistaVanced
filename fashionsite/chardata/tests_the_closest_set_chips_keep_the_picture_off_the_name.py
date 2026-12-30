# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A chip of the closest set page leaves room between the picture and the name of the piece."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, stylesheet


class ChipPictureTests(SimpleTestCase):

    def test_the_picture_has_a_margin_beside_the_name(self):
        self.assertEqual('4px', declared(stylesheet('forms.css'), '.infeasible-items img', 'margin-right')[0])
