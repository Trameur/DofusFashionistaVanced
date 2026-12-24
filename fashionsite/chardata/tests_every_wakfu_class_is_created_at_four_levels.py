# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Every class of the Wakfu data makes a build at levels 20, 110, 200 and 245."""

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_build_options as options
from chardata.models import Char
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_form_for_tests import wakfu_form
from fashionistapulp.structure import get_structure

LEVELS = (20, 110, 200, 245)


class EveryWakfuClassIsCreatedAtFourLevelsTests(TestCase):
    def test_every_class_and_level_makes_a_build_the_solver_can_read(self):
        cache.clear()
        structure = get_structure('wakfu')
        breeds = structure.get_breed_names()
        self.assertEqual(19, len(breeds))
        self.assertEqual(LEVELS[-1], options.top_level(structure))
        self.client.force_login(User.objects.create_user('maker'))
        names = set()
        with wakfu_flag(True):
            for breed in breeds:
                for level in LEVELS:
                    with self.subTest(breed=breed, level=level):
                        response = self.client.post('/wakfu/createproject/', wakfu_form(
                            level=str(level), **{'class': str(breed)}))
                        self.assertEqual(302, response.status_code)
                        char = Char.objects.latest('pk')
                        self.assertEqual(('wakfu', level), (char.game_version, char.level))
                        choices = options.read(char)
                        self.assertEqual(breed, choices.class_id)
                        options.check(structure, level, choices)
                        self.assertEqual('%s %d' % (char.char_class, level), char.name)
                names.add(char.char_class)
        self.assertEqual(len(breeds) * len(LEVELS), Char.objects.count())
        self.assertEqual(len(breeds), len(names))
