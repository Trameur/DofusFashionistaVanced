"""The service worker can fetch /offline/, which is excluded from indexing and hit counts."""
import re

from django.test import TestCase

from chardata.middleware import HIT_SKIP


def _metas(html, name):
    """List of attribute dictionaries for meta tags with the given name."""
    found = []
    for tag in re.findall(r'<meta\b[^>]*>', html):
        attrs = dict(re.findall(r"""([a-zA-Z:-]+)=["']([^"']*)["']""", tag))
        if attrs.get('name') == name:
            found.append(attrs)
    return found


class OfflineIsForTheWorkerNotForGoogle(TestCase):

    def test_the_offline_page_stays_readable_and_says_noindex(self):
        resp = self.client.get('/offline/')
        self.assertEqual(200, resp.status_code)
        robots = _metas(resp.content.decode('utf-8'), 'robots')
        self.assertEqual(1, len(robots), msg=robots)
        self.assertIn('noindex', robots[0].get('content', ''))

    def test_the_page_asked_for_comes_back_by_a_button_or_with_the_connection(self):
        page = self.client.get('/offline/', HTTP_ACCEPT_LANGUAGE='fr').content.decode('utf-8')
        self.assertRegex(page, r'<button[^>]*location\.reload\(\)[^>]*>Réessayer</button>')
        self.assertRegex(page, r'''addEventListener\(['"]online['"]''')

    def test_a_page_readers_ask_for_is_not_noindex(self):
        resp = self.client.get('/encyclopedia/')
        self.assertEqual(200, resp.status_code)
        noindexed = [m for m in _metas(resp.content.decode('utf-8'), 'robots')
                     if 'noindex' in m.get('content', '')]
        self.assertEqual([], noindexed)

    def test_the_worker_s_fetch_is_not_a_visit(self):
        self.assertIsNotNone(HIT_SKIP.match('/offline/'))
        self.assertIsNotNone(HIT_SKIP.match('/sw.js'))
        self.assertIsNone(HIT_SKIP.match('/encyclopedia/'))
        self.assertIsNone(HIT_SKIP.match('/offline-guide/'))
