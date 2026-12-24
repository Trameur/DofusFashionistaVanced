# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The first page of a Wakfu class reads the spells of its own language only."""

import contextlib
import os
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_builds
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_spells_data as spells
from chardata.official_site import _slugify_name
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp.translation import SUPPORTED_LANGUAGES

IOP = 8


class AWakfuClassPageReadsOneLanguageOfSpellsTests(TestCase):
    def setUp(self):
        cache.clear()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')

    def statements(self, language):
        seen = []
        with contextlib.closing(data.connect()) as conn:
            conn.set_trace_callback(seen.append)
            labels = data.stat_labels(conn, language)
        return labels, seen

    def test_a_cold_class_page_builds_the_index_of_its_language_alone(self):
        name = wakfu_builds.class_names('fr')[IOP]
        with mock.patch.object(spells, '_indexes', {}) as held, wakfu_flag(True):
            page = self.client.get('/fr/wakfu/spells/class/%d-%s/'
                                   % (IOP, _slugify_name(name, '')))
            self.assertEqual(200, page.status_code)
            self.assertEqual(['fr'], [language for _stamp, language in held])

    def test_the_names_in_the_links_are_those_of_the_spell_index(self):
        for language in SUPPORTED_LANGUAGES:
            self.assertEqual(
                {breed: _slugify_name(name, '') for breed, name in spells.index(language).classes},
                {breed: _slugify_name(name, '')
                 for breed, name in wakfu_builds.class_names(language).items()}, language)

    def test_the_effect_texts_are_read_only_for_a_stat_no_action_text_names(self):
        with contextlib.closing(data.connect()) as conn:
            actions = conn.execute(
                'SELECT COUNT(*) FROM stat_actions WHERE positive_lines > 0').fetchone()[0]
        for language in SUPPORTED_LANGUAGES:
            labels, seen = self.statements(language)
            read = [one for one in seen if 'effect_texts' in one]
            self.assertIn('hp', labels)
            self.assertLess(len(read), actions // 4, language)

    def test_a_stat_no_action_text_names_is_looked_for_in_the_effect_texts(self):
        with mock.patch.object(data.wakfu_game_text.TextSource, 'action_text',
                               return_value=None):
            _labels, seen = self.statements('en')
        self.assertTrue([one for one in seen if 'effect_texts' in one])
