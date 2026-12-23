# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""In the dark Classic design no button of the build list has the colour of the row it lies on."""
import os
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import STATIC


def _rules(name):
    with open(os.path.join(STATIC, name), encoding='utf-8') as handle:
        text = re.sub(r'/\*.*?\*/', '', handle.read(), flags=re.S)
    return re.findall(r'([^{}]+)\{([^{}]*)\}', text)


def _background(sheet, *wanted):
    found = [re.search(r'background(?:-color)?:\s*(#\w+)', body).group(1).lower()
             for selector, body in _rules(sheet)
             if all(part in selector for part in wanted) and 'background' in body and ':disabled' not in selector]
    return found[-1] if found else None


class TheButtonsOfTheBuildListStandOutOnEveryRowTests(SimpleTestCase):

    def test_a_dark_row_never_has_the_colour_of_its_buttons(self):
        button = _background('common_darktheme.css', '.button-thin,')
        for turn in ('even', 'odd'):
            with self.subTest(row=turn):
                row = _background('forms_darktheme.css', '.register-line-stat', '.load-project-line:nth-child(%s)' % turn)
                own = _background('forms_darktheme.css', '.load-project-line:nth-child(%s) :is(.button-thin' % turn)
                self.assertNotEqual(row, own or button)
