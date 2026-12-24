# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The form of the Wakfu home fills the creation page, and a lock above the level is refused."""
import dataclasses
import re

from chardata import wakfu_build_options as options
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import ResultPageCase
from fashionistapulp.structure import get_structure


def checked(page, name):
    return [re.search(r'value="([^"]*)"', tag).group(1)
            for tag in re.findall(r'<input[^>]*>', page)
            if 'name="%s"' % name in tag and re.search(r'\schecked\b', tag)]


class HomeToSetupTests(ResultPageCase):
    def test_the_home_offers_every_class_and_the_four_elements(self):
        home = self.client.get('/wakfu/')
        classes = get_structure('wakfu').get_breed_names()
        self.assertEqual(len(classes), len(home.context['classes']))
        self.assertEqual({'fire', 'water', 'earth', 'air'},
                         {one['key'] for one in home.context['elements']})
        self.assertIn('action="/wakfu/setup/"', home.content.decode('utf-8'))

    def test_the_creation_page_opens_on_the_class_level_and_elements_of_the_address(self):
        page = self.text('/wakfu/setup/?class=9&level=120&element=air&element=fire')
        self.assertEqual(['9'], checked(page, 'class'))
        self.assertEqual({'air', 'fire'}, set(checked(page, 'element')))
        self.assertRegex(page, r'<input[^>]*name="level"[^>]*>')
        level = next(tag for tag in re.findall(r'<input[^>]*>', page) if 'name="level"' in tag)
        self.assertIn('value="120"', level)

    def test_an_address_with_unknown_values_opens_an_empty_creation_page(self):
        page = self.text('/wakfu/setup/?class=abc&level=9999&element=stone')
        self.assertEqual([], checked(page, 'class'))
        self.assertEqual([], checked(page, 'element'))


class LockAboveTheLevelTests(ResultPageCase):
    def test_a_locked_piece_above_the_level_is_refused_and_one_at_the_level_is_not(self):
        structure = get_structure('wakfu')
        ident = self.stored.item_per_slot['HEAD']
        level = structure.get_item_by_id(ident).level
        choices = dataclasses.replace(options.read(self.char), locked=((ident, 'HEAD'),))
        for asked, refused in ((level, False), (level - 1, True)):
            codes = [one.code for one in options.problems(structure, asked, choices)]
            self.assertEqual(refused, options.LOCKED in codes, asked)

    def test_the_refusal_names_the_locked_piece(self):
        item = get_structure('wakfu').get_item_by_id(self.stored.item_per_slot['HEAD'])
        response = self.client.post('/wakfu/saveproject/%d/' % self.char.pk, wakfu_form(
            level=str(item.level - 1), locked=str(item.id)))
        self.assertEqual(400, response.status_code)
        self.assertRegex(response.context['refusals'][options.LOCKED],
                         r'raise the level\. .+ \(Level %d\)$' % item.level)
