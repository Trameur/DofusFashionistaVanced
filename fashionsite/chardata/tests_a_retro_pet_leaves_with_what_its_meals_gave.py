# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Retro link lists a pet as their catalogue has it: what it was fed goes into the totals."""

import json
import re
import urllib.parse
from unittest import mock

from django.test import override_settings

from chardata import dofusbook_export
from chardata.tests_an_exported_build_comes_back_the_same import _RoundTrip
from chardata.tests_dofusbook_export import champs
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.structure import PET_VARIANT_ID_BASE, get_structure


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class ARetroPetLeavesWithWhatItsMealsGaveTests(_RoundTrip):

    def setUp(self):
        super().setUp()
        self.structure = get_structure('retro')
        self.positions = dofusbook_export.index_by_stat_key()
        self.hat = next(item for item in self.structure.types[200]['Hat']
                        if not item.removed and item.ankama_id)

    def _fed_pet(self):
        """(fed pet, position of its one bonus, value) on a line no scroll or point touches."""
        for item in self.structure.types[200]['Pet']:
            if item.id < PET_VARIANT_ID_BASE['retro'] or item.removed or len(item.stats) != 1:
                continue
            stat_id, value = item.stats[0]
            position = self.positions.get(self.structure.get_stat_by_id(stat_id).key)
            if position is not None and position > max(dofusbook_export.EXO_INDEXES):
                return item, position, value
        raise AssertionError('no fed pet with one bonus')

    def _page(self, pet, theirs, language='en'):
        char = self._build('retro', [self.hat, pet], 'Iop', 200,
                           {name: 0 for name, _key in STATS_NAMES}, {},
                           {'ap_exo': 0, 'mp_exo': 0, 'range_exo': 0})
        entries = [{'official': self.hat.ankama_id, 'effects': [
            {'name': dofusbook_export.VE[self.positions[key]], 'type': 'E', 'min': value, 'max': value}
            for key, value in ((self.structure.get_stat_by_id(stat_id).key, value)
                               for stat_id, value in self.hat.stats) if key in self.positions]},
            {'official': pet.ankama_id, 'effects': theirs}]
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = json.dumps({'data': entries}).encode()
        with mock.patch('chardata.dofusbook_import._urlopen_allowlisted', return_value=answer):
            page = self.client.get('/retro/export/dofusbook/%d/' % char.id,
                                   HTTP_ACCEPT_LANGUAGE=language).content.decode()
        sent = re.search(r'stuff=([^"&\'<> ]+)', page)
        self.assertTrue(sent, 'no link on the page')
        return champs(urllib.parse.unquote(sent.group(1)))[0], page

    def test_the_bonus_of_the_meals_is_in_the_total(self):
        pet, position, value = self._fed_pet()
        plain, _page = self._page(pet, [{'name': dofusbook_export.VE[position], 'type': 'E',
                                         'min': value, 'max': value}])
        fed, page = self._page(pet, [])
        self.assertEqual(value, fed[position] - plain[position])
        self.assertIn('id="export-pet-bonus"', page)

    def test_a_pet_their_catalogue_lists_the_same_adds_nothing(self):
        pet, position, value = self._fed_pet()
        _fm, page = self._page(pet, [{'name': dofusbook_export.VE[position], 'type': 'E',
                                      'min': value, 'max': value}])
        self.assertNotIn('id="export-pet-bonus"', page)

    def test_the_page_says_the_sex_does_not_leave_with_the_build(self):
        pet, _position, _value = self._fed_pet()
        for language, word in (('en', 'the sex'), ('fr', 'le sexe'), ('es', 'el sexo'),
                               ('pt', 'o sexo'), ('de', 'Geschlecht')):
            with self.subTest(language=language):
                self.assertIn(word, self._page(pet, [], language)[1])
