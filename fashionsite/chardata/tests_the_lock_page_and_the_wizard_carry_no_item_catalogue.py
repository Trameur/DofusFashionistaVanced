# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The lock page and the wizard draw a locked piece from its own details, not from a catalogue of every piece."""

import json

from chardata.lock_forbid import get_inclusions_dict
from chardata.tests_a_piece_its_build_cannot_wear_is_refused_at_every_door import _Build
from fashionistapulp.structure import get_structure

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
LOCK_PAGE_CEILING = 125000
WIZARD_PAGE_CEILING = 185000
GELANO_ROWS = (2469, 990000001)


def _prefix(version, language='en'):
    return ('' if language == 'en' else '/' + language) + ('' if version == 'dofus3' else '/' + version)


class _Pages(_Build):

    def _page(self, version, name, char):
        page = self.client.get('%s/%s/%d/' % (_prefix(version), name, char.id))
        self.assertEqual(200, page.status_code)
        return page.content.decode('utf-8')

    def _first_piece(self, version, type_name='Hat'):
        return get_structure(version).get_unique_items_by_type_and_level(type_name, 200)[0]

    def _details(self, version, language, item_id):
        answer = self.client.post('%s/getitemdetails/' % _prefix(version, language), {'item': str(item_id)})
        self.assertEqual(200, answer.status_code)
        return answer.json()


class TheLockPageCarriesNoItemMapTests(_Pages):

    def test_the_lock_page_has_no_item_map_in_any_version(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                html = self._page(version, 'inclusions', self._char(version))
                self.assertNotIn('allItemsPerType', html)
                names = [item.name for item in get_structure(version)
                         .get_unique_items_by_type_and_level('Weapon', 200)[:60] if len(item.name) > 10]
                self.assertTrue(names)
                self.assertEqual([], [name for name in names if name in html])

    def test_the_lock_page_weighs_the_same_in_every_version_and_under_the_ceiling(self):
        sizes = {}
        for version in VERSIONS:
            sizes[version] = len(self._page(version, 'inclusions', self._char(version)).encode('utf-8'))
        self.assertLess(max(sizes.values()), LOCK_PAGE_CEILING, sizes)
        self.assertLess(max(sizes.values()) - min(sizes.values()), 8000, sizes)


class TheWizardCarriesNoItemMapTests(_Pages):

    def test_the_wizard_has_no_item_map_in_any_version(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                html = self._page(version, 'wizard', self._char(version))
                self.assertNotIn('items_by_type', html)
                self.assertNotIn('slot_to_type', html)
                self.assertIn('images_urls', html)

    def test_the_wizard_weighs_under_the_ceiling_in_every_version(self):
        sizes = {version: len(self._page(version, 'wizard', self._char(version)).encode('utf-8'))
                 for version in VERSIONS}
        self.assertLess(max(sizes.values()), WIZARD_PAGE_CEILING, sizes)


class ALockedPieceShowsItsNameTests(_Pages):

    def test_the_details_name_a_piece_in_the_five_languages_in_every_version(self):
        for version in VERSIONS:
            piece = self._first_piece(version, 'Weapon')
            for language in LANGUAGES:
                with self.subTest(version=version, language=language):
                    self.assertEqual(piece.localized_names[language],
                                     self._details(version, language, piece.id)['name'])

    def test_either_row_of_gelano_is_named_gelano_in_the_five_languages(self):
        structure = get_structure('dofus3')
        for item_id in GELANO_ROWS:
            row = structure.get_item_by_id(item_id)
            for language in LANGUAGES:
                with self.subTest(row=item_id, language=language):
                    name = self._details('dofus3', language, item_id)['name']
                    self.assertEqual(row.localized_names[language], name)
                    self.assertFalse(name.startswith('[!]'))

    def test_a_touch_seal_is_named_in_the_five_languages(self):
        seal = get_structure('touch').get_item_by_name('Iop Seal: Power')
        for language in LANGUAGES:
            with self.subTest(language=language):
                self.assertEqual(seal.localized_names[language],
                                 self._details('touch', language, seal.id)['name'])

    def test_the_unprefixed_details_name_a_piece_in_the_language_the_page_sends(self):
        for version in VERSIONS:
            piece = self._first_piece(version, 'Weapon')
            for language in LANGUAGES:
                with self.subTest(version=version, language=language):
                    answer = self.client.post('%s/getitemdetails/' % _prefix(version), {'item': str(piece.id)},
                                              HTTP_X_PAGE_LANGUAGE=language)
                    self.assertEqual(200, answer.status_code)
                    self.assertEqual(piece.localized_names[language], answer.json()['name'])
        self.assertNotEqual(self._first_piece('dofus3', 'Weapon').localized_names['fr'],
                            self._first_piece('dofus3', 'Weapon').localized_names['en'])

    def test_an_unknown_piece_has_no_name_and_no_error(self):
        self.assertEqual({}, self._details('dofus3', 'en', 0))

    def test_the_picker_still_offers_and_locks_a_piece_and_the_page_keeps_it(self):
        piece = self._first_piece('dofus3')
        char = self._char('dofus3')
        self.assertIn(piece.id, self._offered(char, 'hat', piece.name))
        answer = self.client.post('/inclusionspost/%d/' % char.id, {'hat': str(piece.id)})
        self.assertEqual(200, answer.status_code)
        char.refresh_from_db()
        self.assertEqual(piece.id, get_inclusions_dict(char)['hat'])
        html = self._page('dofus3', 'inclusions', char)
        self.assertIn('"hat": %d' % piece.id, html)
        self.assertEqual(piece.localized_names['en'], self._details('dofus3', 'en', piece.id)['name'])
