# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The public name lookup reads an index on UserAlias.alias instead of every row.

MySQL's _ci collation lets the alias__iexact LIKE use it as a range; SQLite only
for equality, since its LIKE ignores case while the column collation does not.
"""
import unittest

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase

from chardata.models import UserAlias


class ThePublicNameLookupReadsAnIndexTests(TestCase):

    def test_the_alias_column_carries_an_index(self):
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(
                cursor, UserAlias._meta.db_table)
        indexed = [name for name, c in constraints.items()
                   if c['index'] and c['columns'] == ['alias']]
        self.assertTrue(indexed, 'no index on chardata_useralias.alias')

    @unittest.skipUnless(connection.vendor == 'sqlite', 'EXPLAIN QUERY PLAN is SQLite')
    def test_a_lookup_by_alias_searches_the_index(self):
        for i in range(20):
            user = User.objects.create_user('alias-%d' % i, 'a%d@test.local' % i, 'pw-42-solid')
            UserAlias.objects.create(user=user, alias='Name%d' % i)
        query = UserAlias.objects.filter(alias='Name7').values('user_id')
        sql, params = query.query.sql_with_params()
        with connection.cursor() as cursor:
            cursor.execute('EXPLAIN QUERY PLAN ' + sql, params)
            plan = ' '.join(str(row[-1]) for row in cursor.fetchall())
        self.assertIn('USING INDEX', plan)
        self.assertIn('alias', plan)
