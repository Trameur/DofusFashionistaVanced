# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The damage page of a shared build repeats one title for every build, so only the build page is indexed."""
import re
from html import unescape

from django.test import TestCase

from chardata.solution_view import shared_build_path
from chardata.tests_the_gallery_shows_the_proof import _build_partage


def _read(html, marker, attribute):
    tags = [tag for tag in re.findall(r'<(?:meta|link)[^>]*>', html) if marker in tag]
    assert len(tags) == 1, (marker, tags)
    return unescape(re.search(attribute + r'="([^"]*)"', tags[0]).group(1)).strip()


class ASharedSpellsPageIsNotIndexedTests(TestCase):

    def _robots(self, path):
        response = self.client.get(path, follow=True)
        self.assertEqual(200, response.status_code, path)
        return _read(response.content.decode('utf-8'), 'name="robots"', 'content')

    def test_the_build_is_indexed_and_its_spells_page_is_not(self):
        path = shared_build_path(_build_partage('SpellsIndex'))
        self.assertEqual('index, follow', self._robots(path))
        spells = path.replace('/s/', '/spells_linked/', 1)
        self.assertNotEqual(path, spells)
        self.assertEqual('noindex, follow', self._robots(spells))
        self.assertEqual('noindex, follow', self._robots('/fr' + spells))
