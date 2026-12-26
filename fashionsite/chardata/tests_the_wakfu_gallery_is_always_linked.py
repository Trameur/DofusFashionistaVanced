# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu menu and home always open the gallery; what promises shared builds waits for one."""

import re

from django.core.cache import cache

from chardata.models import BuildTag, Char
from chardata.wakfu_solution_for_tests import ResultPageCase

GALLERY = re.compile(r'href="[^"]*/wakfu/sharedbuilds/[^"]*"')
PAGES = ('/wakfu/', '/fr/wakfu/', '/wakfu/setup/', '/wakfu/import/text/', '/wakfu/encyclopedia/',
         '/wakfu/encyclopedia/runes/', '/wakfu/spells/', '/wakfu/guides/', '/wakfu/credits/',
         '/wakfu/loadprojects/', '/wakfu/feed/', '/wakfu/workshop/')


def switcher(text):
    """Return header links keyed by game version."""
    found = {}
    for tag in re.findall(r'<a [^>]*data-version="[^>]*>', text):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        found[attrs['data-version']] = attrs['href']
    return found


class TheWakfuGalleryIsAlwaysLinkedTests(ResultPageCase):
    def share(self, shared):
        self.char.link_shared = shared
        self.char.save()
        cache.clear()

    def main(self, path):
        return self.text(path).partition('<div class="shared-builds-container">')[2]

    def test_every_page_links_the_gallery_in_both_menus_with_or_without_a_shared_build(self):
        for shared in (False, True):
            self.share(shared)
            for path in PAGES + (self.path('solution'),):
                with self.subTest(shared=shared, path=path):
                    self.assertGreaterEqual(len(GALLERY.findall(self.text(path))), 2)

    def test_the_home_page_opens_the_gallery_from_its_door_and_its_text_links(self):
        self.share(False)
        page = self.text('/wakfu/')
        door = re.search(r'<a class="fm-door" href="[^"]*/wakfu/sharedbuilds/">', page)
        self.assertIsNotNone(door)
        links = re.search(r'home-links">.*?</p>', page, re.S).group()
        self.assertEqual(1, len(GALLERY.findall(links)))
        self.assertNotIn('order_by=likes', page)

    def test_an_empty_gallery_offers_to_create_a_build_instead_of_filters(self):
        self.share(False)
        page = self.main('/wakfu/sharedbuilds/')
        self.assertIn('Nobody has shared a build yet.', page)
        self.assertRegex(page, r'<a [^>]*href="[^"]*/wakfu/setup/"[^>]*>Create a build</a>')
        self.assertNotIn('filter-search', page)
        self.assertNotIn('No shared builds found', page)

    def test_a_filter_that_keeps_no_shared_build_still_asks_to_change_it(self):
        self.share(True)
        page = self.main('/wakfu/sharedbuilds/?search=nothingcalledthis')
        self.assertIn('No shared builds found', page)
        self.assertIn('filter-search', page)
        self.assertNotIn('Nobody has shared a build yet.', page)

    def test_a_shared_dofus_build_leaves_the_wakfu_gallery_empty(self):
        self.share(False)
        Char.objects.create(
            owner=self.owner, name='DofusOne', char_name='DofusOne', char_class='Iop',
            char_build='', level=110, minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            options=b'', inclusions=b'', exclusions=b'', minimal_solution=b'x',
            link_shared=True, game_version='dofus3')
        self.assertIn('Nobody has shared a build yet.', self.main('/wakfu/sharedbuilds/'))

    def test_the_sitemap_lists_the_gallery_once_a_build_is_shared(self):
        for shared in (False, True):
            self.share(shared)
            pages = self.client.get('/sitemap-pages.xml').content.decode()
            self.assertIn('/wakfu/encyclopedia/</loc>', pages)
            self.assertEqual(shared, '/wakfu/sharedbuilds/</loc>' in pages)

    def test_a_tag_is_plain_text_until_a_build_is_shared(self):
        BuildTag.objects.create(char=self.char, name='donjon', display_name='Donjon')
        for shared in (False, True):
            self.share(shared)
            page = self.text()
            self.assertIn('Donjon', page)
            self.assertEqual(shared, '/wakfu/sharedbuilds/?tag=donjon' in page)

    def test_the_switcher_of_the_dofus_gallery_opens_the_wakfu_home_until_then(self):
        for shared, target in ((False, '/wakfu/'), (True, '/wakfu/sharedbuilds/')):
            self.share(shared)
            found = switcher(self.text('/sharedbuilds/'))
            self.assertEqual(target, found['wakfu'])
            self.assertEqual('/touch/sharedbuilds/', found['touch'])
