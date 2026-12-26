# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import TestCase

from chardata.tests_only_the_first_pasted_build_supplies_items_and_choices import FIRST, SECOND
from chardata.text_build_import import read_items


class RejectedRollTests(TestCase):

    def test_only_the_rolls_before_the_boundary_count(self):
        first = '\n'.join(FIRST.splitlines()[:3])
        for tail in ('', '\n+4 Force'):
            with self.subTest(tail=tail):
                alone = read_items(first + tail, 'dofus3', 'fr')
                both = read_items(first + tail + '\n\n+5 Force\n' + SECOND, 'dofus3', 'fr')
                self.assertTrue(both['second_build'])
                for key in ('second_build', 'second_line'):
                    both.pop(key)
                    alone.pop(key)
                self.assertEqual(alone, both)
