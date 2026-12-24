# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu pages as rendered: a sentence of the English page never comes back in another one."""

import re
from html.parser import HTMLParser
from unittest import mock

from chardata import wakfu_search, wakfu_solution_view
from chardata.wakfu_guides_content import GUIDES
from chardata.wakfu_solution_for_tests import ResultPageCase

LANGUAGES = ('fr', 'es', 'pt', 'de')
WORDS_OF_A_SENTENCE = 4
ATTRIBUTES = ('title', 'aria-label', 'placeholder', 'alt', 'data-confirm', 'data-none',
              'data-failed', 'data-full')
INLINE = {'b', 'strong', 'em', 'i', 'span', 'abbr'}
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source',
        'track', 'wbr'}
SITE = 'Dofus Fashionista'
# The rights line of Ankama is quoted as it is written
QUOTED = 'WAKFU MMORPG: (c)'


class _Texts(HTMLParser):
    """The texts a reader sees, those marked as English on a page of another language aside."""

    def __init__(self, html):
        super().__init__()
        self.open = []
        self.found = []
        self.held = ''
        self.feed(html)
        self.cut()

    def english(self):
        return next((lang for _tag, lang in reversed(self.open) if lang), '') == 'en'

    def keep(self, text):
        text = ' '.join(text.split())
        if text:
            self.found.append((self.english(), text))

    def cut(self):
        self.keep(self.held)
        self.held = ''

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag not in INLINE or attrs.get('lang'):
            self.cut()
        self.open.append((tag, attrs.get('lang')))
        for name in ATTRIBUTES:
            self.keep(attrs.get(name) or '')
        if tag == 'meta' and (attrs.get('name') == 'description'
                              or attrs.get('property') in ('og:title', 'og:description')):
            self.keep(attrs.get('content') or '')
        if tag == 'input' and attrs.get('type') in ('submit', 'button'):
            self.keep(attrs.get('value') or '')
        if tag in VOID:
            self.open.pop()

    def handle_endtag(self, tag):
        held = next((index for index in range(len(self.open) - 1, -1, -1)
                     if self.open[index][0] == tag), None)
        if held is None:
            return
        if tag not in INLINE or self.open[held][1]:
            self.cut()
        del self.open[held:]

    def handle_data(self, text):
        if not self.open or self.open[-1][0] not in ('script', 'style'):
            self.held += text


def sentences(html):
    """(the texts of four words or more in the page's own language, the texts marked as English)."""
    found = _Texts(html).found
    return ({text for _english, text in found
             if len(re.findall(r'[^\W\d_]{2,}', text.replace(SITE, ''))) >= WORDS_OF_A_SENTENCE
             and not text.startswith(QUOTED)},
            {text for english, text in found if english})


class AWakfuPageShowsNoEnglishSentenceInAnotherLanguageTests(ResultPageCase):
    def assert_translated(self, path_of):
        english, _marked = sentences(self.text(path_of('en')))
        self.assertGreater(len(english), 2, path_of('en'))
        for language in LANGUAGES:
            with self.subTest(path=path_of(language)):
                shown, marked = sentences(self.text(path_of(language)))
                self.assertEqual(set(), (shown & english) - marked)

    def assert_paths(self, *paths):
        for path in paths:
            self.assert_translated(
                lambda language, path=path: path if language == 'en' else '/%s%s' % (language, path))

    def test_the_pages_that_make_and_show_a_build(self):
        self.assert_paths(
            '/wakfu/', '/wakfu/setup/', '/wakfu/import/text/',
            *(self.path(name) for name in ('project', 'solution', 'enchant', 'spells')))

    def test_the_pages_that_list_builds_and_items(self):
        self.assert_paths(*('/wakfu/%s/' % name for name in (
            'loadprojects', 'sharedbuilds', 'workshop', 'inventory', 'choose_compare_sets', 'feed',
            'encyclopedia', 'encyclopedia/sets', 'encyclopedia/sublimations', 'encyclopedia/runes',
            'encyclopedia/states', 'encyclopedia/pets', 'encyclopedia/mounts',
            'encyclopedia/sidekicks', 'spells', 'guides', 'credits',
            'loadprojectserror/other_game', 'loadprojectserror/too_many')))

    def test_the_pages_of_a_search_that_gave_no_set(self):
        for cause in wakfu_search.CAUSES:
            with mock.patch.object(wakfu_solution_view, '_failure', return_value=cause):
                self.assert_paths(self.path('infeasible'))

    def test_the_guides_behind_the_slug_of_each_language(self):
        self.client.logout()
        for guide in GUIDES.values():
            self.assert_translated(
                lambda language, guide=guide: '/wakfu/guides/%s/' % guide['i18n'][language]['slug'])
