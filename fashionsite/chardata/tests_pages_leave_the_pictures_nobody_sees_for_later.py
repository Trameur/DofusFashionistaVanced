# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Pictures that start hidden wait until they are shown, and the preset box keeps its room before the script opens it."""

import os
import re

from django.test import SimpleTestCase

HERE = os.path.dirname(__file__)


def _read(*parts):
    with open(os.path.join(HERE, *parts), encoding='utf-8') as handle:
        return handle.read()


def _template(name):
    return _read('templates', 'chardata', name)


class HiddenPicturesTests(SimpleTestCase):

    def test_the_character_and_the_spell_pictures_are_lazy(self):
        self.assertIn('loading="lazy"', re.search(r"<img class='char'[^>]*>", _template('base.html')).group(0))
        self.assertIn('loading="lazy"', re.search(r'<img class="spell-image"[^>]*', _template('spells.html')).group(0))

    def test_every_option_picture_of_the_setup_pages_is_lazy(self):
        for name in ('options.html', 'setup_more_options.html'):
            pictures = re.findall(r'<img .*', _template(name))
            self.assertTrue(pictures)
            for picture in pictures:
                with self.subTest(name=name, picture=picture[:80]):
                    self.assertIn('loading="lazy"', picture)

    def test_the_home_button_pictures_say_their_size_and_stay_small_on_a_phone(self):
        picture = re.search(r'<img [^>]*button\.pic[^>]*>', _template('home.html')).group(0)
        for wanted in ('loading="lazy"', 'width="180"', 'height="244"'):
            self.assertIn(wanted, picture)
        self.assertIn('.giant-button .giant-button-pic img { height: 50px; width: auto; }',
                      _read('static', 'chardata', 'responsive.css'))

    def test_the_build_page_does_not_load_the_widget_library_it_never_calls(self):
        page = _template('solution.html')
        self.assertNotIn('jqueryui.html', page)
        self.assertNotRegex(page + _read('static', 'chardata', 'solution_popup.js'),
                            r'\.(?:sortable|draggable|autocomplete|slider|dialog|tooltip|datepicker)\(')

    def test_the_preset_box_holds_its_room_while_hidden(self):
        css = _read('static', 'chardata', 'responsive.css').replace('\r\n', '\n')
        self.assertRegex(css, r'@media \(scripting: enabled\) \{\n  html:not\(\.fm-modern, \.fm-enhanced\) \.setup-recipes\[hidden\],'
                              r'[^}]*\{ display: block !important; visibility: hidden; \}')
