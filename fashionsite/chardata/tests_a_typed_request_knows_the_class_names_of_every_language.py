# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build request typed in words takes the class by the name the site shows in the reader's language."""
from django.conf import settings
from django.test import SimpleTestCase
from django.utils import translation
from django.utils.translation import gettext

from chardata.nl_parser import parse_build_request
from fashionistapulp.dofus_constants import CHARACTER_CLASSES


class EveryClassNameIsReadTests(SimpleTestCase):

    def test_the_name_shown_in_each_language_gives_its_class(self):
        for language, _name in settings.LANGUAGES:
            with translation.override(language):
                names = {name: gettext(name) for name in CHARACTER_CLASSES}
            for character_class, shown in names.items():
                with self.subTest(language=language, shown=shown):
                    self.assertEqual(character_class,
                                     parse_build_request('%s 200 pvm' % shown)['char_class'])
