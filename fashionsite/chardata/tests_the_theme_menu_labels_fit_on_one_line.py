# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The light and dark entries of the 80 pixel theme menu are one word, so they never wrap."""

from django.test import SimpleTestCase
from django.utils.translation import gettext, override


class TheThemeMenuLabelsTests(SimpleTestCase):

    def test_each_label_is_one_short_word(self):
        for language in ('fr', 'es', 'pt', 'de'):
            with override(language):
                for name in ('Light Theme', 'Dark Theme', 'Auto'):
                    label = gettext(name)
                    with self.subTest(language=language, label=label):
                        self.assertNotIn(' ', label)
                        self.assertNotEqual(name if name != 'Auto' else None, label)
                        self.assertLessEqual(len(label), 11)
