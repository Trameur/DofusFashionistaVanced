# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re
from html import unescape

from django.test import SimpleTestCase, TestCase
from django.utils import translation

from chardata.encyclopedia_view import _monster_seo_description, _resource_seo_description

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
LONGEST = 160
HUBS = ('setup/', 'sharedbuilds/', 'encyclopedia/', 'encyclopedia/sets/',
        'encyclopedia/monsters/', 'encyclopedia/most-used/', 'guides/')


def _meta(page, name):
    tags = [t for t in re.findall(r'<meta[^>]*>', page) if re.search(r'"%s"' % name, t)]
    assert len(tags) == 1, (name, tags)
    return unescape(re.search(r'content="([^"]*)"', tags[0]).group(1))


class SearchDescriptionsTests(TestCase):

    def _page(self, path):
        response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def test_the_hubs_fit_in_every_language_and_version(self):
        for language in LANGUAGES:
            for version in ('', 'retro/', 'touch/', 'dofus2/'):
                for hub in HUBS:
                    if hub.endswith('most-used/') and version:
                        continue
                    path = '/%s%s%s' % ('' if language == 'en' else language + '/', version, hub)
                    with self.subTest(path=path):
                        text = _meta(self._page(path), 'description')
                        self.assertLessEqual(len(text), LONGEST, text)

    def test_a_shared_link_shows_the_same_text_as_a_result(self):
        for version in ('', '/retro'):
            for listing, kind in (('sets', 'set'), ('monsters', 'monster')):
                page = self._page('%s/encyclopedia/%s/' % (version, listing))
                path = re.search(r'%s/encyclopedia/%s/[^"\s>]+' % (version, kind), page).group(0)
                with self.subTest(path=path):
                    page = self._page(path)
                    text = _meta(page, 'description')
                    self.assertEqual(text, _meta(page, 'og:description'))
                    self.assertLessEqual(len(text), LONGEST, text)


class MonsterDescriptionTests(SimpleTestCase):

    GRADES = [{'level': 22}, {'level': 30}]
    DROPS = [{'name': 'Bouftou Wool'}, {'name': 'Bouftou Horn'}, {'name': 'Bouftou Wool'}]

    def test_it_names_level_weakness_and_drops_once(self):
        self.assertEqual(
            'Bouftou: Dofus monster, level 22-30. Weakness: Fire. '
            'Drops: Bouftou Wool, Bouftou Horn. See the spells it casts.',
            _monster_seo_description('Bouftou', self.GRADES, 'Fire', self.DROPS, [{}]))

    def test_it_promises_spells_and_drop_rates_only_where_there_are_some(self):
        self.assertEqual(
            'Bouftou: Dofus monster, level 22-30. Drops: Bouftou Wool, Bouftou Horn. '
            'Its resistances and drop rates.',
            _monster_seo_description('Bouftou', self.GRADES, None, self.DROPS, []))
        self.assertEqual(
            'Bouftou: Dofus monster, level 22-30. See the spells it casts.',
            _monster_seo_description('Bouftou', self.GRADES, None, [], [{}]))

    def test_long_drops_leave_before_the_text_outgrows_a_result(self):
        drops = [{'name': letter * 40} for letter in 'abcd']
        for language in LANGUAGES:
            with self.subTest(language=language), translation.override(language):
                text = _monster_seo_description('B' * 40, self.GRADES, 'Fire', drops, [{}])
                self.assertLessEqual(len('Dofus Retro. ' + text), LONGEST, text)
                self.assertIn('a' * 40, text)
                self.assertNotIn('d' * 40, text)

    def test_a_monster_without_data_still_has_a_sentence(self):
        self.assertEqual('X: Dofus monster.', _monster_seo_description('X', [], None, [], []))


class ResourceDescriptionTests(SimpleTestCase):

    def test_one_recipe_is_singular_in_every_language(self):
        for language, one, many in (
                ('en', '1 crafting recipe.', '2 crafting recipes.'),
                ('fr', '1 recette de craft.', '2 recettes de craft.'),
                ('es', '1 receta de fabricación.', '2 recetas de fabricación.'),
                ('pt', '1 receita de fabricação.', '2 receitas de fabricação.'),
                ('de', '1 Rezept verwendet.', '2 Rezepten verwendet.')):
            with self.subTest(language=language), translation.override(language):
                self.assertTrue(_resource_seo_description('X', 'Y', [1]).endswith(one))
                self.assertTrue(_resource_seo_description('X', 'Y', [1, 2]).endswith(many))
