# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Each changelog entry is a heading one level under the title of its dialog."""
import re

from django.test import TestCase

_TAG = re.compile(r'<(?:div|span)\b[^>]*>')


def _level(tag):
    if not re.search(r'role="?heading\b', tag):
        return None
    return int(re.search(r'aria-level="?(\d)', tag).group(1))


class ChangelogHeadingsTests(TestCase):

    def test_the_entries_sit_one_level_under_the_dialog_title(self):
        page = self.client.get('/faq/').content.decode('utf-8')
        dialog = page[page.index('changelog-header'):]
        title = _level(_TAG.findall(dialog)[0])
        self.assertEqual(2, title)
        content = self.client.get('/changelog-content/').content.decode('utf-8')
        entries = [tag for tag in _TAG.findall(content) if 'cl-title' in tag]
        self.assertGreater(len(entries), 50)
        self.assertEqual({title + 1}, {_level(tag) for tag in entries})
