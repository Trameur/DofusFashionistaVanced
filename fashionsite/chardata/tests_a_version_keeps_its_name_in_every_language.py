# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A version carries the same name in every language: Dofus 3 Beta and Dofus Retro take no accent in French."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata import guides_content
from chardata.readable_versions import native_name, readable_keys, version_names
from fashionistapulp.game_versions import GAME_VERSIONS

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class AVersionKeepsItsNameTests(SimpleTestCase):

    def test_the_menus_and_the_guides_give_the_name_of_the_registry(self):
        for language in LANGUAGES:
            for key in readable_keys():
                with self.subTest(language=language, version=key), translation.override(language):
                    self.assertEqual(GAME_VERSIONS[key].game_name, native_name(key))
                    self.assertEqual(GAME_VERSIONS[key].game_name, guides_content._version_name(key, language))

    def test_the_guide_that_lists_the_versions_writes_them_so(self):
        listed = version_names('en', short=True, conjunction='')
        for language in LANGUAGES:
            with self.subTest(language=language):
                self.assertTrue(guides_content.get_guide('versions-explained', language)['title'].startswith(listed))
