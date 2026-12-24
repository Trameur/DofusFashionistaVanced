# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What a visitor and its owner meet at the public link of a Wakfu build."""

import re

from django.contrib.auth import get_user_model
from django.test import Client

from chardata.encoded_char_id import encode_char_id
from chardata.util import shared_build_path
from chardata.wakfu_solution_for_tests import ResultPageCase


def title(page):
    return re.search(r'<title>(.*?)</title>', page, re.S).group(1).strip()


class ASharedWakfuBuildLinksItsSpellsPageTests(ResultPageCase):
    def shared(self, shared=True):
        self.char.link_shared = shared
        self.char.save()
        return shared_build_path(self.char)

    def test_a_visitor_goes_to_the_spells_page_and_back(self):
        build = self.shared()
        self.client = Client()
        page = self.text(build)
        spells = re.search(r'href="(/wakfu/spells_linked/[^"]+)"', page).group(1)
        self.assertIn(encode_char_id(self.char.id), spells)
        self.assertIn('href="%s"' % build, self.text(spells))

    def test_the_reader_keeps_the_language_of_the_page_both_ways(self):
        self.char.char_name = 'a/b?\nc'
        build = self.shared()
        self.client = Client(headers={'accept-language': 'en'})
        for language in ('fr', 'es', 'pt', 'de'):
            page = self.text('/%s%s' % (language, build))
            spells = re.search(r'<a [^>]*href="([^"]*/wakfu/spells_linked/[^"]+)"', page).group(1)
            back = self.client.get(spells)
            self.assertEqual((200, language), (back.status_code, back.wsgi_request.LANGUAGE_CODE))
            there = back.context['solution_url']
            self.assertIn('href="%s"' % there, self.text(spells))
            again = self.client.get(there)
            self.assertEqual((200, language), (again.status_code, again.wsgi_request.LANGUAGE_CODE))

    def test_the_owner_of_a_private_build_lands_on_it_from_its_public_link(self):
        link = self.shared(False)
        response = self.client.get(link)
        self.assertEqual(self.path('solution'), response['Location'])
        self.assertEqual(403, Client().get(link).status_code)
        other = Client()
        other.force_login(get_user_model().objects.create_user('other', password='x'))
        self.assertEqual(403, other.get(link).status_code)

    def test_a_title_says_the_class_and_the_level_once(self):
        self.assertIn('Braise - Iop 110', title(self.text()))
        self.char.char_name, self.char.name = '', 'Iop 110'
        link = self.shared()
        for path in (self.path('solution'), link):
            self.assertEqual(1, title(self.text(path)).count('Iop 110'))
