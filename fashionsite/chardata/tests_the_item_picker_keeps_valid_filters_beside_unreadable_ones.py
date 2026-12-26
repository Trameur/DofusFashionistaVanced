from django.test import RequestFactory, TestCase

from chardata.item_exchange import _parse_stat_filters
from fashionistapulp.structure import set_current_game_version


class UnreadableItemFilterTests(TestCase):

    def test_bad_keys_and_infinite_minimums_leave_the_valid_filter(self):
        set_current_game_version('dofus3')
        for bad in ('{"key":[]}', '{"key":{}}', '{"key":"vit","min":1e999}'):
            with self.subTest(bad=bad):
                request = RequestFactory().post('/', {
                    'stat_filters_json': '[%s,{"key":"vit","min":7}]' % bad})
                self.assertEqual([{'key': 'vit', 'min': 7}], _parse_stat_filters(request))
