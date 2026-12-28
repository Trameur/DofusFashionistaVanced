# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An AP, MP or range exo on a piece that removes one brings its line to 0, and the copied text brings that line back."""

from django.test import RequestFactory
from django.utils import translation

from chardata.inclusions_view import store_stat_override
from chardata.models import Char
from chardata.lock_forbid import get_stat_overrides
from chardata.solution import get_solution
from chardata.solution_view import _build_share_text
from chardata.tests_a_build_sent_in_the_roxx_norm_comes_back_the_same import _NormRoundTrip
from chardata.text_build_import import read_items
from fashionistapulp.exo_options import exo_per_item, takes_an_exo
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
KEYS = ('ap', 'mp', 'range')
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


def malus_piece(structure, key):
    stat = structure.get_stat_by_key(key)
    return next(item for item in structure.get_items_list()
                if dict(item.stats).get(stat.id) == -1 and takes_an_exo(structure, item)
                and not item.removed and item.ankama_id
                and structure.get_item_by_ankama_id(item.ankama_id) is item), stat


class ACancelledMalusComesBackFromTheCopiedTextTests(_NormRoundTrip):

    def each(self):
        for version in VERSIONS:
            self.version = version
            self.structure = get_structure(version)
            for key in KEYS:
                yield (version, *malus_piece(self.structure, key))

    def forged(self, version, item, stat):
        """(total before, char whose piece carries the exo)."""
        off = 0 if exo_per_item(version) else False
        char, _items = self.make([item.ankama_id], 'Iop',
                                 {'ap_exo': off, 'mp_exo': off, 'range_exo': off})
        set_current_game_version(version)
        before = get_solution(char).get_stats_total()[stat.key]
        self.assertTrue(store_stat_override(char, item.id, stat.id, 1))
        self.assertIsNone(store_stat_override(char, item.id, stat.id, 0))
        return before, Char.objects.get(id=char.id)

    def test_the_exo_gives_one_point_and_no_more(self):
        for version, item, stat in self.each():
            with self.subTest(version=version, stat=stat.key, item=item.name):
                before, char = self.forged(version, item, stat)
                self.assertEqual({item.id: {stat.id: 0}}, get_stat_overrides(char))
                self.assertEqual(before + 1, get_solution(char).get_stats_total()[stat.key])

    def test_the_copied_text_brings_the_line_back_in_every_language(self):
        for version, item, stat in self.each():
            with self.subTest(version=version, stat=stat.key, item=item.name):
                _before, char = self.forged(version, item, stat)
                for language in LANGUAGES:
                    with translation.override(language):
                        text = _build_share_text(RequestFactory().get('/'), char, get_solution(char))
                        read = read_items(text, version, language)
                    self.assertEqual({item.id: {stat.id: 0}}, read['overrides'], (language, text))
                    self.assertEqual([], read['refused_rolls'])

    def test_an_exo_written_beside_the_name_cancels_the_malus(self):
        words = {'ap': 'PA', 'mp': 'PM', 'range': 'PO'}
        for version, item, stat in self.each():
            with self.subTest(version=version, stat=stat.key, item=item.name):
                name = self.structure.get_item_name_in_language(item, 'fr')
                read = read_items('%s (exo %s)' % (name, words[stat.key]), version, 'fr')
                self.assertEqual({item.id: {stat.id: 0}}, read['overrides'])
                self.assertEqual([], read['ignored'])

    def test_a_zero_without_a_sign_is_no_line(self):
        structure = get_structure('dofus3')
        item, _stat = malus_piece(structure, 'range')
        name = structure.get_item_name_in_language(item, 'fr')
        self.assertEqual({}, read_items('%s\n0 PO' % name, 'dofus3', 'fr')['overrides'])
