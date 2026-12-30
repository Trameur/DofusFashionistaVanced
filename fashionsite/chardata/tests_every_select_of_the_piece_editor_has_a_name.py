# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every select of the piece editor on a build page has an accessible name, in five languages."""
import re

from django.test import Client
from django.utils import translation

from chardata.shared_build_comments_for_tests import SharedBuildCase


class PieceEditorNameTests(SharedBuildCase):

    def test_the_selects_the_script_builds_are_named(self):
        owner = Client()
        owner.force_login(self.owner)
        for language in ('en', 'de', 'es', 'fr', 'pt'):
            with self.subTest(language=language):
                path = '/solution/%d/' % self.build.id
                page = owner.get(path if language == 'en' else '/%s%s' % (language, path)).content.decode()
                built = re.findall(r'\$\("<select[^\n]*', page)
                names = [re.search(r"\.attr\('aria-label', '([^']+)'\)", line) for line in built]
                self.assertTrue(built)
                self.assertNotIn(None, names)
                with translation.override(language):
                    expected = [translation.gettext(text) for text in ('Add a stat...', 'Inventory')]
                self.assertEqual(expected, [name.group(1).encode().decode('unicode_escape') if '\\u' in name.group(1)
                                            else name.group(1) for name in names])
