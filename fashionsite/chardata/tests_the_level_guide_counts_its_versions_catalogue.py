# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The level guide counts the sets and the AP and MP pieces of its own version, once per loaded catalogue."""
import re
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import guide_tables, guides_content, worn_gear
from chardata.models import Char, ItemInSharedBuild
from chardata.shared_builds_view import LEVEL_RANGES, _class_level_counts
from chardata.tests_a_class_gets_its_own_gallery import _builds
from fashionistapulp.game_versions import reader_dofus_versions
from fashionistapulp.structure import get_structure

GUIDE = 'what-to-wear-at-each-level'
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class TheLevelFiguresTests(SimpleTestCase):

    def test_the_guide_and_the_galleries_use_the_same_ranges(self):
        self.assertEqual(LEVEL_RANGES, guide_tables.LEVEL_RANGES)

    def test_no_token_is_left_in_any_version_and_language(self):
        for version in reader_dofus_versions():
            for language in LANGUAGES:
                guide = guides_content.get_guide(GUIDE, language, version)
                self.assertEqual(2, guide['body'].count('<table>'), (version, language))
                for field in ('title', 'desc', 'lead', 'body'):
                    self.assertNotIn('[[', guide[field], (version, language, field))

    def test_a_set_stands_at_the_level_of_its_highest_piece(self):
        for version in ('dofus3', 'touch', 'retro'):
            structure = get_structure(version)
            figures = guide_tables.level_figures(version)
            highest = {}
            for item in structure.get_available_items_list():
                if item.set:
                    highest[item.set] = max(item.level, highest.get(item.set, 0))
            for low, high in LEVEL_RANGES:
                in_range = sum(low <= level <= high for level in highest.values())
                self.assertLessEqual(figures['sets'][low], in_range, (version, low))
                self.assertLessEqual(figures['craftable'][low], figures['sets'][low], (version, low))
                self.assertLessEqual(figures['bonus'][low], figures['sets'][low], (version, low))

    def test_mounts_are_not_counted_with_the_gear(self):
        figures = guide_tables.level_figures('dofus3')
        self.assertGreater(figures['pets'][50], figures['boots'][50] + figures['amulets'][50])

    def test_what_the_texts_say_of_the_ranges_holds(self):
        for version in reader_dofus_versions():
            figures = guide_tables.level_figures(version)
            most = max(figures['sets'], key=figures['sets'].get)
            retro = version.startswith('retro')
            self.assertEqual(1 if retro else 150, most, version)
            self.assertEqual(retro, figures['sets'][200] == 0, version)
            self.assertGreater(figures['pets'][50] * 2, sum(figures['pets'].values()), version)
            for low, _high in LEVEL_RANGES[:4]:
                self.assertGreater(figures['amulets'][low] + figures['boots'][low], 0, (version, low))
            if not version.startswith(('touch', 'retro')):
                continue
            structure = get_structure(version)
            levels = [item.level for item in structure.get_available_items_list()
                      if item.level >= 50 and structure.get_type_name_by_id(item.type) == 'Pet']
            self.assertGreater(levels.count(60) * 2, len(levels), version)
            self.assertEqual(60, min(levels), version)

    def test_the_catalogue_is_counted_once(self):
        guide_tables.level_figures('dofus3')
        with mock.patch.object(guide_tables, '_count_levels', side_effect=AssertionError):
            guides_content.get_guide(GUIDE, 'fr', 'dofus3')
            guides_content.head_title_and_desc(GUIDE, 'fr', 'dofus3')


class TheLevelGuidePageTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _html(self, path='/guides/%s/' % GUIDE):
        response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def _wear(self, version, builds, wearers, types=('Hat', 'Pet')):
        structure = get_structure(version)
        worn = [next(item for item in structure.get_available_items_list()
                     if structure.get_type_name_by_id(item.type) == name) for name in types]
        for low, _high in LEVEL_RANGES:
            known = set(Char.objects.values_list('id', flat=True))
            _builds(builds, game_version=version)
            chars = list(Char.objects.exclude(id__in=known))
            Char.objects.filter(id__in=[char.id for char in chars]).update(level=low)
            ItemInSharedBuild.objects.bulk_create(
                ItemInSharedBuild(ankama_id=item.ankama_id, game_version=version, char=char)
                for char in chars[:wearers] for item in worn)
        cache.clear()
        return worn

    def test_the_page_links_the_level_pages_that_exist(self):
        _builds(10)
        _builds(10, char_class='Iop')
        Char.objects.filter(char_class='Cra').update(level=60)
        _builds(10)
        self.assertEqual(['/sharedbuilds/cra/level-50-99/', '/sharedbuilds/cra/level-200/'],
                         re.findall(r'href="([^"]*/sharedbuilds/[a-z]+/level-[^"]*)"', self._html()))

    def test_the_most_worn_pieces_show_with_their_share_and_without_pets(self):
        with mock.patch.object(worn_gear, 'MIN_BUILDS_PER_RANGE', 40):
            hat, _pet = self._wear('dofus3', 40, 30)
            ranges = worn_gear.most_worn_by_range('dofus3', 'en')
            self.assertEqual([[(hat.name, 75)]] * 5,
                             [[(piece['name'], piece['share']) for piece in entry['pieces']]
                              for entry in ranges])
            self.assertIn('(75%)', self._html())

    def test_a_range_with_too_few_builds_hides_the_whole_block(self):
        self._wear('touch', 40, 40)
        self.assertEqual([], worn_gear.most_worn_by_range('touch', 'en'))
        self.assertNotIn('fm-guide-worn"', self._html('/touch/guides/%s/' % GUIDE))

    def test_a_piece_with_too_few_wearers_is_left_out(self):
        with mock.patch.object(worn_gear, 'MIN_BUILDS_PER_RANGE', 40):
            self._wear('dofus3', 40, 29)
            self.assertEqual(5, len(_class_level_counts('dofus3')['Cra'][1]))
            self.assertEqual([], worn_gear.most_worn_by_range('dofus3', 'en'))
