# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu search finds the names holding its words, whatever their order."""

from unittest import TestCase

from django.core.cache import cache

from chardata import wakfu_catalogue_data, wakfu_encyclopedia_data, wakfu_items
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import ResultPageCase


class AWakfuSearchFindsItsWordsInAnyOrderTests(TestCase):
    def test_an_item_search_does_not_care_for_the_order(self):
        index = wakfu_encyclopedia_data.index('fr')
        asked = [{one.id for one in wakfu_encyclopedia_data.filter_items(index, {'q': text})}
                 for text in ('Amulette du Bouftou', 'BOUFTOU amulette', 'bouftou', 'bouftou zzz')]
        self.assertTrue(asked[0])
        self.assertLessEqual(asked[0], asked[1])
        self.assertLess(asked[1], asked[2])
        self.assertEqual(set(), asked[3])
        with wakfu_flag(True):
            self.assertTrue(wakfu_items.search('boots gob', craftable_only=True, language='en'))

    def test_the_runes_sets_and_sublimations_search_the_same_way(self):
        held = wakfu_catalogue_data.catalogue('en')
        self.assertEqual(['Melee Mastery'], [
            one.name for one in wakfu_catalogue_data.filter_named(held.runes, 'mastery melee')])
        name = next(one.name for one in held.sublimations if len(one.name.split()) == 2)
        turned = ' '.join(reversed(name.split()))
        self.assertIn(name, [one.name for one in wakfu_catalogue_data.filter_sublimations(
            held.sublimations, turned)])


class ThePickerSearchesTheSameWayTests(ResultPageCase):
    def test_the_picker_of_a_slot_does_not_care_for_the_order(self):
        cache.clear()
        self.client.force_login(self.owner)
        name = next(one for one in self._names('') if len(one.split()) > 1)
        self.assertIn(name, self._names(' '.join(reversed(name.split()))))

    def _names(self, text):
        return [one['name'] for one in self.client.get(
            '/wakfu/itemexchange/%d/' % self.char.id,
            {'slot': 'LEGS', 'q': text}).context['items_page']]
