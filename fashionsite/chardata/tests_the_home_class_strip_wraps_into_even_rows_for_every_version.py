# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re

from django.test import SimpleTestCase

from chardata.admin_history import LIVE_VERSIONS
from chardata.home_view import quick_start_classes
from chardata.tests_the_setup_stylesheet_support import read_css

BLOCK = re.compile(r'@media \(min-width:(\d+)px\) and \(max-width:(\d+)px\)\{(.*?)\n\}', re.S)
RULE = re.compile(r'\.fm-runway([^{},]*)\{[^{}]*grid-template-columns:repeat\((\d+),')
MORE_THAN = re.compile(r':has\(> :nth-child\((\d+)\)\)')
FEWER_THAN = re.compile(r':not\(:has\(> :nth-child\((\d+)\)\)\)')


def columns(classes, width):
    found = None
    for low, high, body in BLOCK.findall(read_css('modern-home.css').replace('\r\n', '\n')):
        if not int(low) <= width <= int(high):
            continue
        for conditions, count in RULE.findall(body):
            fewer = FEWER_THAN.findall(conditions)
            more = MORE_THAN.findall(FEWER_THAN.sub('', conditions))
            if all(classes < int(n) for n in fewer) and all(classes >= int(n) for n in more):
                found = int(count)
    return found


class TheHomeClassStripWrapsIntoEvenRowsTests(SimpleTestCase):

    def test_every_version_fills_its_rows_from_1200_to_1919(self):
        for version in LIVE_VERSIONS:
            classes = len(quick_start_classes(version))
            self.assertGreater(classes, 0, version)
            for width in (1200, 1280, 1400, 1919):
                with self.subTest(version=version, classes=classes, width=width):
                    self.assertEqual(classes % columns(classes, width), 0)
