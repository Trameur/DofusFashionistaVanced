import re
from pathlib import Path

from django.test import TestCase

from chardata import build_card_view


class BusyCardTests(TestCase):
    def test_the_proxy_can_identify_the_empty_busy_response(self):
        response = build_card_view._busy()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content, b'')
        self.assertEqual(response['Retry-After'], '30')
        self.assertEqual(response['Cache-Control'], 'no-store')
        self.assertEqual(response['X-Fashionista-Card-Busy'], '1')

    def test_card_paths_use_the_same_proxy_and_maintenance_switch_as_other_pages(self):
        config = (Path(__file__).resolve().parents[2] / 'docker/nginx.conf').read_text(encoding='utf-8')
        pattern = next(line.split()[2] for line in config.splitlines()
                       if 'location ~ ' in line and 'card-' in line)
        for prefix in ('', 'fr/', 'retro/', 'pt/wakfu/', 'de/touchbeta/'):
            self.assertRegex('/' + prefix + 's/Blue/Moon/Q1/card-medium-en.png', pattern)
        self.assertIsNone(re.match(pattern, '/s/Test/Z9/'))
        card = config.split('location ~ ' + pattern, 1)[1].split('\n        }', 1)[0]
        page = config.split('location / {', 1)[1].split('\n        }', 1)[0]
        for line in page.splitlines():
            if line.strip().startswith(('proxy_', 'set ', 'if ', 'return ', 'add_header ', 'limit_', 'expires ')):
                self.assertIn(line.strip(), card)
        self.assertIn('error_page 502 504 =503 /maintenance.html;', card)
        self.assertIn('error_page 503 =503 $card_error_page;', card)
