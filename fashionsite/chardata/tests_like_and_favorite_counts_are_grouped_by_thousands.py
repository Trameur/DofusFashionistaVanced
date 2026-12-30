# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Like and favorite counts are grouped by thousands, on the page and after a vote."""

import os
import re

from django.template import engines
from django.test import SimpleTestCase
from django.utils import translation

HERE = os.path.dirname(os.path.abspath(__file__))
PAGES = ('feed.html', 'home.html', 'shared_builds.html', 'solution.html', 'user_profile.html',
         'wakfu/home.html', 'wakfu/build_head.html')
COUNT = re.compile(r'\{\{\s*((?:\w+\.)*(?:like_count|favorite_count|total_likes_received|total_favorites_received))'
                   r'[^}]*\}\}')


def read(*parts):
    with open(os.path.join(HERE, *parts), encoding='utf-8') as source:
        return source.read()


class LikeAndFavoriteCountsTests(SimpleTestCase):

    def test_every_page_groups_them(self):
        for page in PAGES:
            found = list(COUNT.finditer(read('templates', 'chardata', *page.split('/'))))
            self.assertGreaterEqual(len(found), 2, page)
            for match in found:
                values = 4321
                for name in reversed(match.group(1).split('.')):
                    values = {name: values}
                with self.subTest(page=page, count=match.group(0)), translation.override('de'):
                    shown = engines['django'].from_string('{% load l10n %}' + match.group(0)).render(values)
                    self.assertEqual('4.321', shown)

    def test_the_answer_to_a_vote_is_grouped_too(self):
        for parts in (('templates', 'chardata', 'shared_builds.html'),
                      ('templates', 'chardata', 'solution.html'),
                      ('static', 'chardata', 'wakfu-tools.js')):
            with self.subTest(file=parts[-1]):
                source = read(*parts)
                self.assertNotRegex(source, r'\.text\(response\.\w+_count\)|textContent = answer\[')
                self.assertIn('(window.groupedFigure || String)(', source)
