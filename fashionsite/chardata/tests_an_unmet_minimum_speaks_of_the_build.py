# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A minimum the gear does not meet is put on the build, never on a project."""
from django.test import SimpleTestCase
from django.utils import translation
from fashionistapulp.modelresult import _


class AnUnmetMinimumSpeaksOfTheBuildTests(SimpleTestCase):

    def test_the_owner_of_the_minimum_is_the_build_in_each_language(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with self.subTest(language=language), translation.override(language):
                self.assertRegex(_('project').lower(), r'\bbuild$')
