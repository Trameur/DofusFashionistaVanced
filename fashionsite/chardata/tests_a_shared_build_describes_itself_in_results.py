# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The search result of a shared build carries its version and pieces, like the preview of its link."""
import re
from html import unescape

from django.test import TestCase

from chardata.solution_view import shared_build_path
from chardata.tests_the_gallery_shows_the_proof import _build_partage


def _read(html, marker, attribute):
    tags = [tag for tag in re.findall(r'<(?:meta|link)[^>]*>', html) if marker in tag]
    assert len(tags) == 1, (marker, tags)
    return unescape(re.search(attribute + r'="([^"]*)"', tags[0]).group(1)).strip()


class ASharedBuildDescribesItselfInResultsTests(TestCase):

    def test_the_description_is_the_one_of_the_preview(self):
        path = shared_build_path(_build_partage('ResultBuild'))
        for language in ('', '/fr'):
            html = self.client.get(language + path, follow=True).content.decode('utf-8')
            description = _read(html, 'name="description"', 'content')
            self.assertIn('200, Dofus 3: ', description)
            self.assertEqual(_read(html, 'property="og:description"', 'content'),
                             description)

    def test_the_preview_names_the_canonical_address(self):
        path = shared_build_path(_build_partage('ResultBuild'))
        html = self.client.get(path, follow=True).content.decode('utf-8')
        self.assertEqual(_read(html, 'rel="canonical"', 'href'),
                         _read(html, 'property="og:url"', 'content'))
