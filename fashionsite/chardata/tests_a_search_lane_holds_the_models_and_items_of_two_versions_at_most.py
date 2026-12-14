# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search lane keeps the pooled models and item structures of the default version and of its current search only; the web keeps them all."""
import gc
import io
import weakref
from collections import defaultdict
from queue import Queue
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase

from chardata import long_search
from fashionistapulp import model_pool, structure
from fashionistapulp.model import Model
from fashionistapulp.structure import get_structure, set_current_game_version


class _IsolatedCaches(SimpleTestCase):

    def setUp(self):
        patcher = mock.patch.object(model_pool, '_model_queues', defaultdict(Queue))
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.dict(structure._structure_singletons, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(set_current_game_version, 'dofus3')

    def pool(self, *versions):
        for version in versions:
            model_pool._model_queues[version].put(SimpleNamespace(version=version))

    def pooled_versions(self):
        return set(model_pool._model_queues)

    def structure_versions(self):
        return set(structure._structure_singletons)


class TheLaneDropsTheOtherVersionsTests(_IsolatedCaches):

    def test_the_pool_keeps_the_default_and_the_current_version_only(self):
        self.pool('dofus3', 'beta', 'retro', 'touch')
        long_search.free_other_versions('retro')
        self.assertEqual({'dofus3', 'retro'}, self.pooled_versions())

    def test_the_structures_keep_the_default_and_the_current_version_only(self):
        structure._structure_singletons.update(
            dofus3=object(), beta=object(), retro=object(), touch=object())
        long_search.free_other_versions('beta')
        self.assertEqual({'dofus3', 'beta'}, self.structure_versions())

    def test_a_default_version_search_keeps_the_default_alone(self):
        self.pool('dofus3', 'retro')
        structure._structure_singletons.update(dofus3=object(), retro=object())
        long_search.free_other_versions('dofus3')
        self.assertEqual({'dofus3'}, self.pooled_versions())
        self.assertEqual({'dofus3'}, self.structure_versions())

    def test_a_dropped_version_leaves_nothing_holding_its_items(self):
        set_current_game_version('touch')
        model_pool.return_model(Model())
        dropped = weakref.ref(get_structure('touch'))
        long_search.free_other_versions('beta')
        gc.collect()
        self.assertIsNone(dropped())

    def test_a_version_dropped_then_asked_again_is_built_again(self):
        set_current_game_version('touch')
        first = get_structure('touch')
        long_search.free_other_versions('beta')
        again = get_structure('touch')
        self.assertIsNot(first, again)
        self.assertEqual(len(first.get_items_list()), len(again.get_items_list()))


    def test_a_drop_forgets_the_encyclopedia_caches_keyed_on_a_structure_id(self):
        from chardata import encyclopedia_view as ev
        structure._structure_singletons.update(dofus3=object(), touch=object())
        with mock.patch.dict(ev._light_core_cache, {1: 'stale'}), \
                mock.patch.dict(ev._light_index_cache, {(1, 'fr'): 'stale'}), \
                mock.patch.dict(ev._item_groups_cache, {1: 'stale'}):
            long_search.free_other_versions('beta')
            self.assertEqual(({}, {}, {}), (ev._light_core_cache, ev._light_index_cache,
                                            ev._item_groups_cache))

    def test_nothing_dropped_keeps_the_encyclopedia_caches(self):
        from chardata import encyclopedia_view as ev
        structure._structure_singletons.update(dofus3=object())
        with mock.patch.dict(ev._light_core_cache, {1: 'kept'}):
            long_search.free_other_versions('dofus3')
            self.assertEqual({1: 'kept'}, ev._light_core_cache)

class OnlyTheLaneFreesTests(_IsolatedCaches):

    def run_job(self, free_versions):
        char = SimpleNamespace(pk=7, id=7, deleted=False, game_version='retro')
        chars = mock.MagicMock()
        chars.filter.return_value.select_related.return_value.first.return_value = char
        searches = mock.MagicMock()
        searches.filter.return_value.values_list.return_value.first.return_value = 0
        with mock.patch.object(long_search.Char, 'objects', chars), \
                mock.patch.object(long_search.LongSearch, 'objects', searches), \
                mock.patch.object(long_search, '_stand_in'), \
                mock.patch.object(long_search, '_input_key'), \
                mock.patch.object(long_search, '_solve', side_effect=RuntimeError('stop')), \
                mock.patch.object(long_search, '_finish'), \
                mock.patch.object(long_search.logger, 'exception'), \
                mock.patch.object(long_search, 'free_other_versions') as free:
            long_search.run(SimpleNamespace(pk=3, char_id=7, tries=0, args=''), free_versions)
        return free

    def test_a_lane_search_frees_the_versions_other_than_its_builds(self):
        self.run_job(True).assert_called_once_with('retro')

    def test_a_search_run_without_the_lane_flag_frees_nothing(self):
        self.run_job(False).assert_not_called()

    def test_the_lane_command_asks_its_searches_to_free_the_other_versions(self):
        with mock.patch('chardata.management.commands.long_search_worker.work_once',
                        return_value=True) as work_once, \
                mock.patch('chardata.management.commands.long_search_worker.release'):
            call_command('long_search_worker', lane=0, once=True, stdout=io.StringIO())
        self.assertIs(True, work_once.call_args.kwargs['free_versions'])
