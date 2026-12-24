# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Builds and sets for the tests of the Wakfu result page."""

from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_build_options, wakfu_search, wakfu_solution
from chardata.models import Char
from chardata.solution import set_minimal_solution
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_model import PROVEN

IOP, LEVEL = 8, 110


def make_char(owner, level=LEVEL, **choices):
    char = Char.objects.create(
        owner=owner, name='Braise', char_name='Braise', char_class='Iop', char_build='',
        level=level, minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
        inclusions=b'', exclusions=b'', minimal_solution=b'', link_shared=False,
        game_version='wakfu')
    wakfu_build_options.store(char, wakfu_build_options.WakfuChoices(**{
        'class_id': IOP, 'preset': 'damage_melee_single', 'elements': ('fire',), **choices}))
    return char


def pieces(level=LEVEL, positions=('HEAD', 'NECK', 'CHEST', 'BELT')):
    """{slot: id} of one game item per slot, the same at each call."""
    structure = get_structure('wakfu')
    fits = structure.get_type_positions()
    found = {}
    for item in sorted(structure.get_available_items_list(), key=lambda one: (-one.level, one.id)):
        for position in positions:
            if (position not in found and item.level <= level and item.stats
                    and (item.type, position) in fits):
                found[position] = item.id
    return found


def make_solution(char, **facts):
    """A stored set of real items; key is the one of the build's choices."""
    made = {
        'item_per_slot': pieces(), 'level': char.level, 'class_id': IOP,
        'preset': 'damage_melee_single', 'elements': ('fire',), 'value': 10.0,
        'status': PROVEN, 'settled': True, 'settled_by': 'key', 'seconds': 4.0,
        'totals': {'ap': 9, 'dmg_fire_percent': 200, 'dmg_in_percent': 50, 'res_in_percent': 100},
        'sheet_totals': {'ap': 9, 'dmg_fire_percent': 200, 'res_in_percent': 100},
        'life': 2000, 'sheet_life': 1900, 'turn_damage': 1234.5, 'passive_slots': 3,
        'origin': wakfu_solution.SEARCH,
        'data_version': wakfu_solution.current_data_version(wakfu_solution.KIND),
        'key': wakfu_search.Search(char).key}
    return wakfu_solution.WakfuSolution(**{**made, **facts})


class ResultPageCase(TestCase):
    """Wakfu switched on, an owner signed in and a build that holds a set."""

    def setUp(self):
        cache.clear()
        switched = wakfu_flag(True)
        switched.__enter__()
        self.addCleanup(switched.__exit__, None, None, None)
        self.owner = get_user_model().objects.create_user('wakfu_owner', password='x')
        self.client.force_login(self.owner)
        self.char = make_char(self.owner)
        self.stored = make_solution(self.char)
        set_minimal_solution(self.char, self.stored)

    def path(self, name, char=None):
        return '/wakfu/%s/%d/' % (name, (char or self.char).id)

    def text(self, path=None):
        response = self.client.get(path or self.path('solution'))
        self.assertEqual(200, response.status_code)
        return response.content.decode('utf-8')

    def held(self):
        self.char.refresh_from_db()
        return wakfu_solution.read(self.char)

    def choices(self):
        self.char.refresh_from_db()
        return wakfu_build_options.read(self.char)

    def solving(self, found):
        """Search.run gives `found`, or raises it; the mock counts its calls."""
        return mock.patch.object(
            wakfu_search.Search, 'run',
            **({'side_effect': found} if isinstance(found, Exception)
               else {'return_value': found}))
