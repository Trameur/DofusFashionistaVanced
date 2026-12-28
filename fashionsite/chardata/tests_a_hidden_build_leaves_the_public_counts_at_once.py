# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build its owner hides or deletes leaves the kept public counts and the item and set pages with the same request."""
from unittest import mock

from django.core.cache import caches
from django.db.models import QuerySet
from django.urls import reverse

from chardata import public_counts
from chardata.encyclopedia_view import _get_builds_using, _get_builds_using_set
from chardata.models import Char, ItemInSharedBuild
from chardata.shared_builds_view import class_build_counts
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors


class HiddenBuildCountsTests(_Doors):

    def hide(self):
        self.client.force_login(self.owner)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(200, self.client.post(
                reverse('hide_sharing_link', args=[self.live.pk])).status_code)

    def test_a_kept_class_count_drops_a_build_hidden_by_its_owner(self):
        self.assertEqual({'Iop': 2}, class_build_counts('dofus3'))
        self.hide()
        self.assertEqual({'Iop': 1}, class_build_counts('dofus3'))

    def test_a_kept_class_count_drops_a_deleted_build(self):
        self.assertEqual({'Iop': 2}, class_build_counts('dofus3'))
        self.client.force_login(self.owner)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('delete_projects'), {'projects': '[%d]' % self.live.pk})
        self.live.refresh_from_db()
        self.assertTrue(self.live.deleted)
        self.assertEqual({'Iop': 1}, class_build_counts('dofus3'))

    def test_a_hidden_build_stays_out_when_the_store_drops_the_mark(self):
        self.assertEqual({'Iop': 2}, class_build_counts('dofus3'))
        self.hide()
        caches['fights'].delete(public_counts.KEY % 'dofus3')
        self.assertEqual({'Iop': 1}, class_build_counts('dofus3'))

    def test_a_count_begun_before_the_hide_is_not_kept_after_it(self):
        annotate = QuerySet.annotate

        def hide_after_counting(rows, *args, **kwargs):
            found = list(annotate(rows, *args, **kwargs))
            with mock.patch.object(QuerySet, 'annotate', annotate):
                self.hide()
            return mock.Mock(order_by=lambda *_fields: found)

        with mock.patch.object(QuerySet, 'annotate', hide_after_counting):
            class_build_counts('dofus3')
        self.assertEqual({'Iop': 1}, class_build_counts('dofus3'))

    def test_the_kept_api_total_drops_a_hidden_build_of_another_page(self):
        url = '/api/v1/shared-builds/?page_size=1'
        first = self.client.get(url).json()
        self.assertEqual(2, first['total'])
        self.assertNotIn(self.live_code, str(first))
        self.hide()
        self.assertEqual(1, self.client.get(url).json()['total'])


class HiddenBuildEncyclopediaTests(_Doors):

    def wear(self, char, count):
        for item in range(1, count + 1):
            ItemInSharedBuild.objects.create(char=char, ankama_id=item)

    def test_a_build_hidden_between_the_ranking_and_the_read_is_not_linked_on_a_set(self):
        self.wear(self.live, 2)
        self.wear(self.other_live, 2)
        in_bulk = QuerySet.in_bulk

        def hide_then_read(rows, *args, **kwargs):
            Char.objects.filter(pk=self.live.pk).update(link_shared=False)
            return in_bulk(rows, *args, **kwargs)

        with mock.patch.object(QuerySet, 'in_bulk', hide_then_read):
            links = _get_builds_using_set([1, 2], 'dofus3')
        self.assertEqual([self.other_live.char_name], [link['name'] for link in links])

    def test_hidden_builds_leave_their_place_to_public_ones_on_an_item(self):
        self.wear(self.live, 1)
        self.wear(self.other_live, 1)
        Char.objects.filter(pk=self.live.pk).update(link_shared=False, view_count=50)
        self.assertEqual([self.other_live.char_name],
                         [link['name'] for link in _get_builds_using(1, 'dofus3', limit=1)])
        for _ in range(3):
            hidden = Char.objects.get(pk=self.live.pk)
            hidden.pk = None
            hidden.save()
            self.wear(hidden, 1)
        self.assertEqual([self.other_live.char_name],
                         [link['name'] for link in _get_builds_using(1, 'dofus3', limit=1)])
