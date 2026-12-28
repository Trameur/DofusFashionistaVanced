from types import SimpleNamespace
from unittest.mock import patch

from django.template import Context, Template
from django.test import TestCase

from chardata import encyclopedia_view
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read


class EncyclopediaTests(TestCase):
    def test_the_footer_offers_a_build_only_when_the_upper_action_does(self):
        source = _read('templates', 'chardata', 'encyclopedia_item.html')
        start = source.index('<div class="encyclopedia-cta">')
        footer = Template('{% load i18n version_url %}' + source[start:source.index('{% ad_unit', start)])
        for allowed in (False, True):
            item = {'name': 'Dawn', 'ankama_id': 42, 'owns_its_id': True, 'can_build_around': allowed}
            html = footer.render(Context({'item': item}))
            self.assertEqual(allowed, 'encyclopedia-cta-line' in html)
            self.assertEqual(allowed, '?item=42' in html)
            self.assertIn('encyclopedia-cta-btn-ghost', html)

    def test_an_unknown_type_preserves_the_page_and_its_canonical_address(self):
        path = '/encyclopedia/'
        entries = []
        for key in range(1, 41):
            name = 'Dawn %d' % key
            item = SimpleNamespace(id=key, ankama_id=key, ankama_type='equipment',
                                   level=key, name=name, or_name=name)
            entries.append({'item': item, 'name': name, 'level': key, 'stats_map': {},
                            'raw_type_name': 'Hat' if key > 1 else 'Ring'})
        with patch.object(encyclopedia_view, '_get_light_index', return_value=entries), \
                patch.object(encyclopedia_view, '_get_stat_lines', return_value=[]):
            plain = self.client.get(path, {'page': 2}).context
            odd = self.client.get(path, {'page': 2, 'type': 'forgotten-slot'}).context
            ring = self.client.get(path, {'type': 'Ring'}).context
        self.assertEqual(1, ring['items_count'])
        self.assertEqual(plain['items_count'], odd['items_count'])
        self.assertEqual('', odd['selected_type'])
        self.assertEqual(2, odd['items_page'].number)
        self.assertEqual(plain['canonical_url'], odd['canonical_url'])
        self.assertNotIn('type=', odd['page_query_prefix'])
        self.assertTrue(odd['canonical_url'].endswith('?page=2'))
