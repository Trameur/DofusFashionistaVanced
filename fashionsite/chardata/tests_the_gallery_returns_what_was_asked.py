# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The boxes ticked in the gallery find the builds they name, and its page links repeat the search as it was typed."""
import re
from html import unescape
from unittest import mock
from urllib.parse import parse_qs

from django.core.cache import caches
from django.test import TestCase

from chardata import shared_builds_view
from chardata.models import Char
from chardata.smart_build import _generate_build_line
from chardata.tests_the_gallery_filters_share_their_checks import _solution


class _Gallery(TestCase):

    def setUp(self):
        for name in ('default', 'fights', 'best_turn'):
            caches[name].clear()

    def share(self, name, *aspects):
        return Char.objects.create(
            name=name, char_name=name, char_class='Iop', char_build=_generate_build_line(aspects),
            level=200, minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
            inclusions=b'', exclusions=b'', minimal_solution=_solution(False),
            link_shared=True, game_version='dofus3')

    def names(self, **query):
        answer = self.client.get('/sharedbuilds/', query, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, answer.status_code)
        return sorted(build['char'].name for build in answer.context['builds'])


class TheBoxesFindTheBuildsTheyNameTests(_Gallery):

    # The page ticks the four elements along with Omni
    OMNI = {'check_%s' % aspect: 'on' for aspect in ('omni', 'str', 'int', 'cha', 'agi')}

    def test_omni_and_balanced_find_a_balanced_omni_build(self):
        self.share('balanced omni', 'omni', 'str', 'int', 'cha', 'agi')
        self.share('omni with a focus', 'omni', 'vit')
        self.share('balanced strength', 'str')
        self.assertEqual(['balanced omni', 'omni with a focus'], self.names(**self.OMNI))
        self.assertEqual(['balanced omni'], self.names(check_balanced='on', **self.OMNI))
        self.assertEqual(['balanced strength'], self.names(check_balanced='on', check_str='on'))

    def test_critical_hits_leaves_out_the_builds_that_avoid_them(self):
        self.share('hits', 'str', 'crit')
        self.share('avoids', 'str', 'noncrit')
        self.assertEqual(['hits'], self.names(check_crit='on'))
        self.assertEqual(['avoids'], self.names(check_noncrit='on'))


class ThePageLinksRepeatTheSearchTests(_Gallery):

    def test_every_page_link_carries_the_search_as_typed(self):
        for number in range(4):
            self.share('A+B & 50%% #%d' % number)
        asked = {'search': 'A+B & 50% #', 'order_by': 'views', 'page': '2'}
        with mock.patch.object(shared_builds_view, 'SHARED_BUILDS_PAGE_SIZE', 1):
            page = self.client.get('/sharedbuilds/', asked).content.decode('utf-8')
        pagination = re.search(r'(?s)<div class="?pagination"?>.*?</div>', page).group(0)
        links = [parse_qs(unescape(link)) for link in re.findall(r'href="?\?([^">\s]+)', pagination)]
        self.assertEqual(['1', '1', '1', '3', '3', '4', '4'],
                         sorted(link['page'][0] for link in links))
        for link in links:
            self.assertEqual(([asked['search']], ['views'], 1),
                             (link['search'], link['order_by'], len(link['page'])))
