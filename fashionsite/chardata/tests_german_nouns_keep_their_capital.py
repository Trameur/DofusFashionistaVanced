# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""German pages keep the capital of a noun that other languages write in lower case."""
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import translation

from chardata import encyclopedia_view


class GermanNounTests(TestCase):

    def test_the_monster_list_counts_its_monsters_with_the_noun_of_the_language(self):
        for language, noun in (('de', 'Monster'), ('fr', 'monstres'), ('en', 'monsters')):
            with self.subTest(language=language):
                page = self.client.get('/encyclopedia/monsters/', HTTP_ACCEPT_LANGUAGE=language,
                                       follow=True).content.decode('utf-8')
                self.assertRegex(page, r'\d %s\b' % noun)


class GermanDescriptionTests(SimpleTestCase):

    def test_a_resource_description_writes_its_kind_as_the_language_does(self):
        for language, label, written in (('de', 'Ressource', 'Ressource'), ('fr', 'Ressource', 'ressource'),
                                         ('en', 'Resource', 'resource')):
            with self.subTest(language=language), translation.override(language), \
                    mock.patch.object(encyclopedia_view, 'get_supported_language', lambda: language):
                text = encyclopedia_view._resource_seo_description('X', label, [1])
                self.assertIn(' %s ' % written, text)
