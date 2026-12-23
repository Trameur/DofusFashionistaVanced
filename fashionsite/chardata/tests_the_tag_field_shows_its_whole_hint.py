# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The field that adds a tag to a build is wide enough for its hint in the five languages."""
from django.test import SimpleTestCase
from django.utils.translation import gettext, override

from chardata.tests_the_setup_stylesheet_support import _declarations, read_css


class TheTagFieldShowsItsWholeHintTests(SimpleTestCase):

    def test_the_field_leaves_more_than_half_an_em_for_each_letter(self):
        body = read_css('solution_overrides.css').split('.build-tag-add input {', 1)[1].split('}', 1)[0]
        width = _declarations(body)['width'][0]
        self.assertTrue(width.endswith('em'), width)
        for language in ('en', 'fr', 'de', 'es', 'pt'):
            with self.subTest(language=language), override(language):
                self.assertGreater(float(width[:-2]), 0.7 * len(gettext('+ Add tag')))
