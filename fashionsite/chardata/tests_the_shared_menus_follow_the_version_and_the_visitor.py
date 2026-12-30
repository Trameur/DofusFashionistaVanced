# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Menu and footer links stay in the version read; guests see no owner tools."""
import re

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import resolve

from chardata.wakfu_flag_for_tests import wakfu_flag

_HREF = re.compile(r'<a\b[^>]*href="?([^"\s>]+)')
PREFIXES = {'dofus3': '', 'beta': '/beta', 'dofus2': '/dofus2', 'touch': '/touch',
            'retro': '/retro'}
OWNER_TOOLS = ('/wakfu/workshop/', '/wakfu/inventory/')


class SharedMenusTests(TestCase):

    def _links(self, address):
        response = self.client.get(address)
        self.assertEqual(200, response.status_code)
        return _HREF.findall(response.content.decode('utf-8'))

    def test_guides_and_privacy_keep_the_version(self):
        for language in ('', '/fr'):
            for version, prefix in PREFIXES.items():
                links = self._links('%s%s/faq/' % (language, prefix))
                for page, times in (('guides', 3), ('privacy', 1)):
                    with self.subTest(language=language, version=version, page=page):
                        own = '%s%s/%s/' % (language, prefix, page)
                        found = [link for link in links if link.endswith('/%s/' % page)
                                 and '/wakfu/' not in link]
                        self.assertEqual([own] * times, found)
                        self.assertEqual(200, self.client.get(own).status_code)

    @wakfu_flag(True)
    def test_wakfu_keeps_its_guides_and_the_common_privacy_page(self):
        links = self._links('/wakfu/encyclopedia/')
        self.assertEqual({'/wakfu/guides/'},
                         {link for link in links if link.endswith('/guides/')})
        privacy = {link for link in links if link.endswith('/privacy/')}
        self.assertEqual({'/privacy/'}, privacy)
        self.assertEqual('privacy', resolve(privacy.pop()).url_name)

    @wakfu_flag(True)
    def test_the_wakfu_owner_tools_wait_for_an_account(self):
        guest = self._links('/wakfu/encyclopedia/')
        for tool in OWNER_TOOLS:
            self.assertNotIn(tool, guest)
        self.client.force_login(User.objects.create_user('reader'))
        member = self._links('/wakfu/encyclopedia/')
        for tool in OWNER_TOOLS:
            self.assertEqual(2, member.count(tool))
