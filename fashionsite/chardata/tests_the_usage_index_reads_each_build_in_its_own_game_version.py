import pickle
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from chardata.models import Char, ItemInSharedBuild, ItemPopularity
from chardata.solution import get_solution
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_current_game_version, get_structure, set_current_game_version


class UsageIndexTests(TestCase):
    def setUp(self):
        self.addCleanup(set_current_game_version, get_current_game_version())
        set_current_game_version('dofus3')

    def build(self, version, slot, item, shared=True):
        return Char.objects.create(
            name='Quartz', char_name='Quartz', char_class='Iop', level=200,
            link_shared=shared, game_version=version,
            minimal_solution=pickle.dumps(ModelResultMinimal({slot: item.id}, {
                'origin': 'generated', 'options': {}, 'char_level': 200,
                'locked_equips': {}, 'base_stats_by_attr': {}}, {})))

    def test_the_beta_amulet_counts_private_wearers_but_names_only_the_public_one(self):
        amulet = get_structure('beta').get_item_by_ankama_id(16340)
        public = self.build('beta', 'amulet', amulet)
        self.build('beta', 'amulet', amulet, False)
        call_command('reindex_builds_by_item', stdout=StringIO())
        self.assertEqual('dofus3', get_current_game_version())
        self.assertEqual(2, ItemPopularity.objects.get(game_version='beta', ankama_id=16340).builds)
        self.assertEqual(public.pk, ItemInSharedBuild.objects.get(game_version='beta', ankama_id=16340).char_id)
        self.assertFalse(ItemPopularity.objects.filter(game_version='dofus3', ankama_id=16340).exists())

    def test_a_failed_read_restores_the_callers_version_and_the_pass_visits_every_build(self):
        item = get_structure('dofus3').get_item_by_ankama_id(26066)
        builds = [self.build('dofus3', 'dofus1', item) for _ in range(3)]
        seen = []
        set_current_game_version('retro')

        def read(build):
            seen.append((build.pk, get_current_game_version()))
            if len(seen) != 2:
                raise ValueError('unreadable')
            return get_solution(build)

        with patch('chardata.management.commands.reindex_builds_by_item.get_solution', side_effect=read):
            call_command('reindex_builds_by_item', stdout=StringIO())
        self.assertEqual('retro', get_current_game_version())
        self.assertCountEqual([(build.pk, 'dofus3') for build in builds], seen)
        self.assertEqual(1, ItemPopularity.objects.get(game_version='dofus3', ankama_id=26066).builds)
