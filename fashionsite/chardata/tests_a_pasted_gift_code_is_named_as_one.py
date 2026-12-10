# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A paste that is only an Ankama gift code is named as one, kept and counted under its own reason."""

from django.test import SimpleTestCase, override_settings

from chardata.models import ImportAttempt
from chardata.text_build_import import is_gift_code
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import (
    ALL_SITES, _ImportPage, _names)

GIFT = 'This looks like an Ankama gift code, not a build.'
NO_ITEM = 'No item in that text matched our catalogue'


class TheGiftCodeShapeTests(SimpleTestCase):

    def test_sixteen_letters_and_digits_with_or_without_separators_are_a_code(self):
        for text in ('QZ7K2M9PL4XW8RTA', '  QZ7K2M9PL4XW8RTA\n', 'QZ7K-2M9P-L4XW-8RTA',
                     'QZ7K 2M9P L4XW 8RTA'):
            self.assertTrue(is_gift_code(text), text)

    def test_a_code_without_a_digit_or_without_a_letter_is_not_one(self):
        for text in ('QZXKBMWPLHXWERTA', '7302958147302961', 'QZ7K-2M9P-L4XW'):
            self.assertFalse(is_gift_code(text), text)

    def test_a_code_next_to_other_text_is_not_one(self):
        self.assertFalse(is_gift_code('QZ7K2M9PL4XW8RTA\nGelano'))
        self.assertFalse(is_gift_code('QZ7K2M9PL4XW8RTAB'))


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class TheImportPageNamesAGiftCodeTests(_ImportPage):

    def test_a_gift_code_paste_says_so_and_is_kept_under_gift_code(self):
        response = self._post({'text': ' H4TR-9WQ2-ZK7M-3BXP '})
        self.assertContains(response, GIFT)
        self.assertNotContains(response, NO_ITEM)
        row = ImportAttempt.objects.get()
        self.assertEqual(('error', 'gift_code'), (row.outcome, row.reason))
        self.assertEqual(' H4TR-9WQ2-ZK7M-3BXP ', row.text)

    def test_a_letters_only_paste_still_says_no_item(self):
        response = self._post({'text': 'QZXKBMWPLHXWERTA'})
        self.assertContains(response, NO_ITEM)
        self.assertEqual('no_item', ImportAttempt.objects.get().reason)

    def test_a_code_with_item_names_reads_the_items(self):
        response = self._post({'text': '\n'.join(['QZ7K2M9PL4XW8RTA'] + _names(2))})
        self.assertNotContains(response, GIFT)
        self.assertNotContains(response, NO_ITEM)
