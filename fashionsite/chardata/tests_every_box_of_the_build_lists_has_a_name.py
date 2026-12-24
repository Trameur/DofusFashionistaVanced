# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A screen reader names each tick box of the build list and each link field of the comparison
picker."""

import re
from html import unescape

from django.contrib.auth import get_user_model
from django.test import TestCase

from chardata.models import Char


class EveryBoxOfTheBuildListsHasANameTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user('boxes', password='x')
        self.client.force_login(self.owner)

    def char(self, **fields):
        return Char.objects.create(**{**dict(
            owner=self.owner, name='', char_name='', char_class='Iop', char_build='', level=50,
            minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'',
            exclusions=b'', minimal_solution=b'', link_shared=False,
            game_version='dofus3'), **fields})

    def names(self, path, marker):
        html = self.client.get(path).content.decode('utf-8')
        tags = [tag for tag in re.findall(r'<input[^>]*>', html) if marker in tag]
        found = [re.search(r"""aria-label=(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", tag)
                 for tag in tags]
        return [unescape(next(filter(None, one.groups()), '')) for one in found]

    def test_each_box_is_named_after_its_build(self):
        self.char(name='Fire & "ice"')
        self.char(char_name='Bob')
        self.char()
        names = self.names('/loadprojects/', 'project-checkbox')
        self.assertEqual(3, len(names))
        self.assertEqual({'Fire & "ice"', 'Bob', 'Iop'}, set(names))

    def test_the_four_link_fields_have_four_names(self):
        names = self.names('/choose_compare_sets/', 'compare-link-input')
        self.assertEqual(['Link to build %d' % one for one in (1, 2, 3, 4)], names)
