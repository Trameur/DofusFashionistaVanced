# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build named with dots keeps a working address on the profile, the feed, the home page and its own pages."""
import re

from django.core.cache import cache

from chardata.data_versions import current_data_version
from chardata.home_view import _score_featured_builds
from chardata.models import Char, UserFollow
from chardata.solution_view import shared_build_path
from chardata.spells_view import spells_linked_path
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import (
    A_READER, _Doors, wear_a_hat)


class DotNameLinkTests(_Doors):

    def setUp(self):
        super().setUp()
        self.addCleanup(cache.clear)
        wear_a_hat(self.live)

    def name(self, name):
        Char.objects.filter(pk=self.live.pk).update(char_name=name, view_count=500)
        self.live.refresh_from_db()

    def links(self, path):
        response = self.client.get(path, HTTP_USER_AGENT=A_READER)
        self.assertEqual(200, response.status_code, path)
        return [link for link in re.findall(r'href="([^"]*)"', response.content.decode())
                if self.live_code in link.split('?')[0]]

    def test_every_page_links_an_address_without_dot_segments(self):
        UserFollow.objects.create(follower=self.stranger, followed=self.owner)
        for name in ('.', '..'):
            self.name(name)
            self.client.logout()
            pages = [shared_build_path(self.live), spells_linked_path(self.live, self.live_code),
                     '/user/sharer/']
            found = {page: self.links(page) for page in pages}
            self.client.force_login(self.stranger)
            found['/feed/'] = self.links('/feed/')
            for page, links in found.items():
                with self.subTest(name=name, page=page):
                    self.assertTrue(links)
                    slugs = {link.split('?')[0].rstrip('/').split('/')[-2] for link in links}
                    self.assertEqual({'iop-200'}, slugs)

    def test_a_featured_build_named_with_dots_has_a_slug(self):
        self.name('..')
        Char.objects.filter(pk=self.live.pk).update(solved_version=current_data_version('dofus3'))
        featured = {build['encoded_char_id']: build['char_name']
                    for build in _score_featured_builds('dofus3')}
        self.assertEqual('iop-200', featured[self.live_code])
