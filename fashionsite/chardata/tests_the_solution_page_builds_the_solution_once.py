# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The solution page builds the character's solution once per request, on the owner, guest and snapshot pages."""
import pickle
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata import solution_view
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char, CharBaseStats, SolutionGeneration


def _a_solution():
    from fashionistapulp.modelresult import ModelResultMinimal
    from fashionistapulp.structure import get_structure
    structure = get_structure('dofus3')
    picked = {}
    for slot, type_name in (('hat', 'Hat'), ('cloak', 'Cloak'), ('amulet', 'Amulet')):
        picked[slot] = next(item.id for item in structure.get_items_list()
                            if structure.get_type_name_by_id(item.type) == type_name
                            and not getattr(item, 'removed', False) and item.level <= 200)
    return pickle.dumps(ModelResultMinimal(
        picked,
        {'options': {'ap_exo': False, 'mp_exo': False},
         'origin': 'generated', 'char_level': 200,
         'base_stats_by_attr': {'Vitality': 100, 'Wisdom': 0, 'Strength': 300,
                                'Intelligence': 0, 'Chance': 0, 'Agility': 0},
         'locked_equips': {}}, {}))


class TheSolutionPageBuildsTheSolutionOnceTests(TestCase):

    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user('once-owner', 'o@test.local', 'pw-42-solid')
        blob = _a_solution()
        self.char = Char.objects.create(
            name='once', char_name='witness', char_class='Iop', char_build='Str', level=200,
            minimum_stats=b'', minimum_crits=b'', stats_weight=pickle.dumps({'str': 1}),
            options=b'', inclusions=b'', exclusions=b'', owner=self.owner,
            game_version='dofus3', link_shared=True, deleted=False, minimal_solution=blob)
        CharBaseStats.objects.create(char=self.char, stat='Strength', total_value=300,
                                     scrolled_value=0)
        self.generation = SolutionGeneration.objects.create(
            char=self.char, game_version='dofus3', minimal_solution=blob)

    def _get(self, path, login):
        if login:
            self.client.force_login(self.owner)
        real = solution_view.get_solution
        with mock.patch.object(solution_view, 'get_solution', side_effect=real) as built:
            response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return built.call_count

    def test_the_owner_page_builds_it_once(self):
        self.assertEqual(1, self._get('/solution/%d/' % self.char.pk, login=True))

    def test_the_shared_page_builds_it_once(self):
        self.assertEqual(1, self._get('/s/witness/%s/' % encode_char_id(self.char.pk),
                                      login=False))

    def test_a_snapshot_page_builds_the_current_one_once(self):
        self.assertEqual(1, self._get(
            '/solutiongeneration/%d/%d/' % (self.char.pk, self.generation.pk), login=True))
