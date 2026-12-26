# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from unittest.mock import patch

from django.db.models.query import QuerySet
from django.test import TestCase

from chardata.account_deletion import destroy_account
from chardata.account_deletion_fixtures import a_build, a_password_account
from chardata.models import Char, LongSearch


class DeletionLocksTests(TestCase):

    def test_the_ordered_lock_query_is_evaluated_before_deleting_searches(self):
        owner = a_password_account()
        first = a_build(owner, 'Fog', shared=False)
        second = a_build(owner, 'Pine', shared=True)
        other = a_password_account('another', 'another@test.local')
        a_build(other, 'Dune', shared=True)
        events = []
        fetch, delete = QuerySet._fetch_all, QuerySet.delete

        def fetched(rows):
            fresh = rows._result_cache is None
            fetch(rows)
            if fresh and rows.model is Char and rows.query.select_for_update:
                events.append((rows.query.order_by, list(rows._result_cache)))

        def deleted(rows):
            if rows.model is LongSearch:
                events.append('searches')
            return delete(rows)

        with patch.object(QuerySet, '_fetch_all', fetched), patch.object(QuerySet, 'delete', deleted):
            removed = destroy_account(owner.pk)
        self.assertEqual([first.pk, second.pk], removed.build_ids)
        self.assertEqual([(('pk',), removed.build_ids), 'searches'], events)
