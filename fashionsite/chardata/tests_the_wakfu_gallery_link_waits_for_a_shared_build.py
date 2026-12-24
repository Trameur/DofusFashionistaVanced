# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""No page links the Wakfu gallery while it is empty; every menu does once a build is shared."""

import re

from django.core.cache import cache

from chardata.models import BuildTag, Char
from chardata.wakfu_solution_for_tests import ResultPageCase

GALLERY = re.compile(r'href="[^"]*/wakfu/sharedbuilds/[^"]*"')
PAGES = ('/wakfu/', '/fr/wakfu/', '/wakfu/setup/', '/wakfu/import/text/', '/wakfu/encyclopedia/',
         '/wakfu/encyclopedia/runes/', '/wakfu/spells/', '/wakfu/guides/', '/wakfu/credits/',
         '/wakfu/loadprojects/', '/wakfu/feed/', '/wakfu/workshop/')


def switcher(text):
    """{version: address} of the header switcher."""
    found = {}
    for tag in re.findall(r'<a [^>]*data-version="[^>]*>', text):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        found[attrs['data-version']] = attrs['href']
    return found


class TheWakfuGalleryLinkWaitsForASharedBuildTests(ResultPageCase):
    def share(self, shared):
        self.char.link_shared = shared
        self.char.save()
        cache.clear()

    def test_no_page_links_the_gallery_while_no_build_is_shared(self):
        self.share(False)
        for path in PAGES + (self.path('solution'),):
            self.assertEqual([], GALLERY.findall(self.text(path)), path)

    def test_every_page_links_the_gallery_once_a_build_is_shared(self):
        self.share(True)
        for path in PAGES + (self.path('solution'),):
            self.assertTrue(GALLERY.findall(self.text(path)), path)

    def test_a_shared_dofus_build_does_not_open_the_wakfu_gallery_link(self):
        self.share(False)
        Char.objects.create(
            owner=self.owner, name='DofusOne', char_name='DofusOne', char_class='Iop',
            char_build='', level=110, minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            options=b'', inclusions=b'', exclusions=b'', minimal_solution=b'x',
            link_shared=True, game_version='dofus3')
        self.assertEqual([], GALLERY.findall(self.text('/wakfu/')))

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
