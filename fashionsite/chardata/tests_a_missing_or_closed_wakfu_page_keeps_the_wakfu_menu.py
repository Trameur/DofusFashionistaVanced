# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The error pages and the shared stylesheet of the Wakfu pages, and the Dofus pages without them."""

from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext

from chardata.wakfu_solution_for_tests import ResultPageCase

MENU = 'href="/wakfu/spells/"'
SHEET = 'chardata/wakfu-shared'


class WakfuErrorPageTests(ResultPageCase):
    def page(self, path, status):
        self.client.logout()
        answer = self.client.get(path)
        self.assertEqual(status, answer.status_code, path)
        return answer.content.decode('utf-8')

    def test_an_unknown_wakfu_address_keeps_the_menu_and_the_description_of_wakfu(self):
        html = self.page('/wakfu/nothing-here/', 404)
        self.assertIn(MENU, html)
        self.assertIn('for your class, your level', html)
        self.assertIn(SHEET, html)

    def test_a_private_wakfu_build_keeps_the_menu_and_the_description_of_wakfu(self):
        html = self.page('/wakfu/solution/%d/' % self.char.id, 403)
        self.assertIn(MENU, html)
        self.assertIn('for your class, your level', html)

    def test_a_private_wakfu_build_names_the_link_its_owner_sees_and_the_button_that_makes_it(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with self.subTest(language=language), translation.override(language):
                path = reverse('wakfu:solution', args=(self.char.id,))
                html = self.page(path, 403)
                self.assertIn('"%s"' % gettext('Public link'), html)
                self.assertIn('"%s"' % gettext('Share this build'), html)
                self.assertNotIn("'%s'" % gettext('Get link to share'), html)

    def test_an_unknown_dofus_address_shows_nothing_of_wakfu(self):
        html = self.page('/nothing-here/', 404)
        self.assertNotIn(MENU, html)
        self.assertNotIn('for your class, your level', html)
        self.assertNotIn(SHEET, html)

    def test_only_the_wakfu_build_list_loads_the_wakfu_rules(self):
        self.assertIn(SHEET, self.text('/wakfu/loadprojects/'))
        self.assertNotIn(SHEET, self.text('/loadprojects/'))
