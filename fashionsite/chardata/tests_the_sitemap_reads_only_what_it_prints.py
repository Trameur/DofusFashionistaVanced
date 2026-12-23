# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The pages sitemap reads the columns it prints and never the stored set of a build."""

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata.encoded_char_id import encode_char_id
from chardata.models import Char


class TheSitemapReadsOnlyWhatItPrints(TestCase):

    def _builds(self, count):
        owner = User.objects.create_user('mapper%d' % count, 'mapper@x.test')
        return [Char.objects.create(owner=owner, name='b', char_name=name, char_class='Iop',
                                    level=200, link_shared=True, minimal_solution=b'set')
                for name in [''] + ['Build %d' % number for number in range(count - 1)]]

    def _read(self):
        with CaptureQueriesContext(connection) as seen:
            xml = self.client.get('/sitemap-pages.xml').content.decode('utf-8')
        return xml, [query['sql'] for query in seen]

    def test_no_stored_set_is_selected_and_no_build_costs_a_query(self):
        self._builds(1)
        self._read()
        _xml, few = self._read()
        builds = self._builds(6)
        xml, many = self._read()
        self.assertEqual(len(few), len(many))
        for build in builds:
            self.assertIn('/%s/</loc>' % encode_char_id(build.pk), xml)
        selected = [sql.split(' FROM ')[0] for sql in many if 'ORDER BY' in sql and 'view_count' in sql]
        self.assertTrue(selected)
        for columns in selected:
            self.assertNotIn('minimal_solution', columns)
            self.assertNotIn('stats_weight', columns)
