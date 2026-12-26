from unittest.mock import patch

from django.test import TestCase

from chardata import middleware
from chardata.models import VisitSource


class ArrivalTests(TestCase):
    def test_another_writer_inserts_just_before_get_or_create(self):
        original = VisitSource.objects.get_or_create

        def concurrent_insert(defaults, **key):
            VisitSource.objects.create(**key, count=1)
            return original(defaults=defaults, **key)

        for room, source in ((True, 'orchard'), (False, 'other')):
            with self.subTest(source=source), patch.object(
                    middleware, '_source_has_room', return_value=room), patch.object(
                    VisitSource.objects, 'get_or_create', side_effect=concurrent_insert):
                middleware.record_arrival(('orchard' if room else 'garden', 'link', 'apples'),
                                          'fr', 'be', True)
                row = VisitSource.objects.get(source=source)
                self.assertEqual(row.count, 2)
                self.assertEqual(row.country, 'BE')
                self.assertEqual(row.campaign, 'apples' if room else '')
