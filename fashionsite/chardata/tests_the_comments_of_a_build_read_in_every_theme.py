# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The report dialog, the error line and the login link of the comments serve every design and theme."""
import os
import re

from django.conf import settings
from django.template.loader import get_template
from django.test import SimpleTestCase

HERE = os.path.join(settings.BASE_DIR, 'chardata')


def _luminance(colour):
    channels = [int(colour[place:place + 2], 16) / 255 for place in (1, 3, 5)]
    linear = [one / 12.92 if one <= .03928 else ((one + .055) / 1.055) ** 2.4 for one in channels]
    return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]


def _contrast(one, other):
    high, low = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (high + .05) / (low + .05)


class TheCommentsOfABuildReadInEveryTheme(SimpleTestCase):

    def setUp(self):
        with open(os.path.join(HERE, 'static', 'chardata', 'solution_overrides.css'), encoding='utf-8') as sheet:
            self.sheet = sheet.read()

    def value(self, selector, name):
        rule = re.search(r'(?m)^%s \{([^}]*)\}' % re.escape(selector), self.sheet)
        self.assertIsNotNone(rule, selector)
        return re.search(r'(?:^|;)\s*%s:\s*([^;]+);' % name, rule.group(1)).group(1)

    def test_the_dialog_follows_the_surface_of_the_design_and_is_dark_without_one(self):
        for selector, text in (('.report-modal-content', '#111111'),
                               ('html.fm-dark .report-modal-content', '#eeeeee')):
            behind = re.fullmatch(r'var\(--fm-surface, (#\w+)\)', self.value(selector, 'background')).group(1)
            behind = behind if len(behind) == 7 else '#' + ''.join(one * 2 for one in behind[1:])
            self.assertGreaterEqual(_contrast(text, behind), 7)

    def test_the_error_line_reads_on_a_light_and_on_a_dark_surface(self):
        self.assertGreaterEqual(_contrast(self.value('.comment-error', 'color'), '#f0ede4'), 4.5)
        self.assertGreaterEqual(_contrast(self.value('html.fm-dark .comment-error', 'color'), '#2c3630'), 4.5)

    def test_the_comment_box_of_a_wakfu_build_takes_the_colours_of_its_page(self):
        with open(os.path.join(HERE, 'static', 'chardata', 'wakfu-tools.css'), encoding='utf-8') as sheet:
            self.sheet = sheet.read()
        self.assertEqual(('transparent', 'inherit'), tuple(
            self.value('.wakfu-comments .comment-textarea', name) for name in ('background', 'color')))

    def test_the_login_link_leads_back_to_the_build_and_errors_are_announced(self):
        with open(get_template('chardata/solution.html').origin.name, encoding='utf-8') as page:
            source = page.read()
        self.assertIn("{% url 'login_page' %}?next={{ request.get_full_path|urlencode:'' }}", source)
        for name in ('comment_error', 'report_error'):
            self.assertRegex(source, r'id="%s"[^>]*role="alert"' % name)
