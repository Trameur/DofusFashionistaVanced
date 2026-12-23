# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The setup page, the class guide and a shared build link the class galleries that are indexed, in their own version and language."""
import re

from django.core.cache import cache
from django.test import TestCase

from chardata.guides_content import slug_for
from chardata.models import Char
from chardata.solution_view import shared_build_path
from chardata.tests_a_class_gets_its_own_gallery import _builds


def _gallery_links(html):
    return re.findall(r'href="([^"]*/sharedbuilds/[a-z]+/)"', html)


class TheClassGalleriesAreLinkedTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        _builds(10)
        _builds(9, char_class='Iop')
        _builds(10, char_class='Iop', game_version='retro')

    def _html(self, path):
        response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def test_the_setup_page_links_the_indexed_classes_of_its_version(self):
        for path, expected in (('/setup/', '/sharedbuilds/cra/'),
                               ('/fr/setup/', '/fr/sharedbuilds/cra/'),
                               ('/retro/setup/', '/retro/sharedbuilds/iop/')):
            self.assertEqual([expected], _gallery_links(self._html(path)), path)

    def test_a_version_without_enough_builds_shows_no_empty_block(self):
        self.assertNotIn('fm-class-galleries', self._html('/touch/setup/'))

    def test_only_the_class_guide_links_them(self):
        for language in ('en', 'fr'):
            links = _gallery_links(self._html(
                '/guides/%s/' % slug_for('choosing-your-class', language)))
            self.assertEqual(1, len(links), language)
            self.assertTrue(links[0].endswith('/sharedbuilds/cra/'), links)
        self.assertEqual([], _gallery_links(self._html(
            '/guides/%s/' % slug_for('getting-started', 'en'))))

    def test_a_shared_build_links_the_gallery_of_its_class(self):
        cra = Char.objects.filter(char_class='Cra').first()
        page = self._html(shared_build_path(cra))
        self.assertEqual(['/sharedbuilds/cra/'], _gallery_links(page))
        self.assertIn('>Cra Builds</a>', page)
        self.assertIn('"item": "https://dofusfashionista.gg/sharedbuilds/cra/"', page)
        iop = Char.objects.filter(char_class='Iop', game_version='dofus3').first()
        self.assertEqual([], _gallery_links(self._html(shared_build_path(iop))))
