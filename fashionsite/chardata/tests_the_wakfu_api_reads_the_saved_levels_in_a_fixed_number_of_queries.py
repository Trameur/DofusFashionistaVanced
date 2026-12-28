from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata import wakfu_builds
from chardata.encoded_char_id import encode_char_id
from chardata.solution import set_minimal_solution
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution import WakfuSolution
from chardata.wakfu_solution_for_tests import make_char


class SavedWakfuApiLevelsTests(TestCase):

    def setUp(self):
        switched = wakfu_flag(True)
        switched.__enter__()
        self.addCleanup(switched.__exit__, None, None, None)
        self.addCleanup(cache.clear)
        label = patch.object(wakfu_builds, 'class_label', return_value='Iop')
        label.start()
        self.addCleanup(label.stop)
        self.owner = User.objects.create_user('wakfu-api-author')

    def shared_build(self, saved_level, setup_level=183):
        build = make_char(self.owner, level=setup_level)
        build.name = 'NoName'
        build.link_shared = True
        set_minimal_solution(build, WakfuSolution(level=saved_level))
        return build

    def request(self, path, **params):
        cache.clear()
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(path, params)
        self.assertEqual(200, response.status_code)
        return response.json(), len(queries.captured_queries)

    def test_the_list_and_detail_use_the_saved_level_for_the_name_and_the_level(self):
        build = self.shared_build(110)
        page, _ = self.request('/api/v1/shared-builds/', game_version='wakfu')
        detail, _ = self.request('/api/v1/shared-builds/%s/' % encode_char_id(build.pk))
        self.assertEqual(1, len(page['results']))
        for entry in (page['results'][0], detail):
            self.assertEqual(('Iop 110', 110), (entry['name'], entry['level']))

    def test_a_cold_tier_list_loads_all_its_sets_in_a_fixed_number_of_queries(self):
        self.shared_build(110)
        one, one_count = self.request('/api/v1/tier-list/', game_version='wakfu')
        for level in (125, 140, 155):
            self.shared_build(level)
        many, many_count = self.request('/api/v1/tier-list/', game_version='wakfu')
        self.assertEqual(one_count, many_count)
        self.assertEqual(1, len(one['sections'][0]['top']))
        self.assertEqual({('Iop %d' % level, level) for level in (110, 125, 140, 155)},
                         {(entry['name'], entry['level']) for entry in many['sections'][0]['top']})
