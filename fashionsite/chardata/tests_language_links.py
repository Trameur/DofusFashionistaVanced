# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Language flags must link to the localized page when it has a URL."""
import re

from django.test import TestCase

LANGUAGES = ('fr', 'es', 'pt', 'de')

PAGES_WITH_ALTERNATES = (
    '/',
    '/encyclopedia/',
    '/guides/',
    '/encyclopedia/sets/',
    '/encyclopedia/monsters/',
    '/encyclopedia/item/equipment/44-twiggy-sword/',
    '/setup/',
    '/support/',
    '/privacy/',
)

_ANCHOR = re.compile(r'<a\b[^>]*id="flag-([a-z]{2})"[^>]*>')
_BUTTON = re.compile(r'<button\b[^>]*id="flag-([a-z]{2})"[^>]*>')
_HREF = re.compile(r'href="([^"]*)"')


class LanguageFlagsAreCrawlableLinksTests(TestCase):

    def _page(self, url):
        response = self.client.get(url, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(response.status_code, 200,
                         '%s answered %s' % (url, response.status_code))
        return response.content.decode('utf-8', 'replace')

    def test_a_page_that_knows_its_alternates_links_to_all_of_them(self):
        for url in PAGES_WITH_ALTERNATES:
            html = self._page(url)
            linked = set(_ANCHOR.findall(html))
            self.assertEqual(
                linked, set(LANGUAGES),
                '%s offers %s as links; the flags that are still buttons are '
                '%s' % (url, sorted(linked), sorted(_BUTTON.findall(html))))

    def test_every_flag_link_answers(self):
        checked = 0
        broken = []
        for url in PAGES_WITH_ALTERNATES:
            html = self._page(url)
            for tag in re.findall(r'<a\b[^>]*id="flag-[a-z]{2}"[^>]*>', html):
                href = _HREF.search(tag)
                language = re.search(r'id="flag-([a-z]{2})"', tag).group(1)
                if href is None or not href.group(1):
                    broken.append((url, language, '(no href)', '-'))
                    continue
                target = href.group(1)
                checked += 1
                status = self.client.get(target).status_code
                if status != 200:
                    broken.append((url, language, target, status))
        self.assertFalse(broken, 'these flag links do not answer 200: %s'
                         % broken[:6])
        self.assertEqual(
            checked, len(PAGES_WITH_ALTERNATES) * len(LANGUAGES),
            'examined %d flag links over %d pages; expected %d, so some page '
            'is offering fewer flags than it should'
            % (checked, len(PAGES_WITH_ALTERNATES),
               len(PAGES_WITH_ALTERNATES) * len(LANGUAGES)))

    def test_a_flag_without_a_destination_stays_a_focusable_button(self):
        """A flag without a destination must stay keyboard focusable."""
        from django.conf import settings
        from django.template.loader import render_to_string
        html = render_to_string('chardata/language-selector.html',
                                {'experiments': settings.EXPERIMENTS,
                                 'alternate_urls': {}})
        self.assertEqual(
            set(_BUTTON.findall(html)), set(LANGUAGES),
            'the selector should keep four buttons, it has %s'
            % sorted(_BUTTON.findall(html)))
        self.assertFalse(
            _ANCHOR.findall(html),
            'with no alternate url a flag cannot be a link: %s'
            % sorted(_ANCHOR.findall(html)))

    def test_german_is_named_by_a_link_because_no_sitemap_carries_it(self):
        html = self._page('/encyclopedia/item/equipment/44-twiggy-sword/')
        german = [tag for tag in
                  re.findall(r'<a\b[^>]*id="flag-de"[^>]*>', html)]
        self.assertEqual(len(german), 1,
                         'expected one German flag link, found %d' % len(german))
        target = _HREF.search(german[0]).group(1)
        self.assertTrue(target, 'the German flag carries no href')
        self.assertEqual(self.client.get(target).status_code, 200,
                         '%s does not answer' % target)
