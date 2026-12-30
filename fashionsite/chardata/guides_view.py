# -*- coding: utf-8 -*-
"""Guides hub and guide pages."""
import re
from urllib.parse import urlsplit

from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse, NoReverseMatch
from django.conf import settings
from django.utils import translation
from django.utils.translation import get_language

from chardata.util import set_response
from chardata import guides_content
from chardata.encyclopedia_view import _absolute_versioned_url
from chardata.guide_level_text import worn_words
from chardata.shared_builds_view import class_galleries, level_galleries
from chardata.worn_gear import most_worn_by_range
from fashionistapulp.game_versions import prefixed_reader_versions

from chardata.url_language import split_language_prefix
from chardata.url_language import (is_routed, mark_varies_on_cookie,
                                   redirect_target_for_user,
                                   SITE_URL)

# Guide bodies link plain paths ("/setup/"), add the reader's version prefix
VERSION_PREFIXES = tuple(prefixed_reader_versions())
_BODY_LINK = re.compile(r'href="(/[^"]*)"')
_GUIDE_PAGE = re.compile(r'/guides/[^/?#]')


def add_version_prefix(html, game_version):
    if not html or game_version == 'dofus3' or game_version not in VERSION_PREFIXES:
        return html

    def prefixed(match):
        path = match.group(1)
        first = path.split('/', 2)[1] if path.count('/') > 1 else ''
        if first in VERSION_PREFIXES or first in ('static', 'media'):
            return match.group(0)
        return 'href="/%s%s"' % (game_version, path)

    return _BODY_LINK.sub(prefixed, html)


def add_language_prefix(html, language):
    if not html or language == settings.LANGUAGE_CODE:
        return html

    def prefixed(match):
        address = '/%s%s' % (language, match.group(1))
        if _GUIDE_PAGE.search(address) or not is_routed(urlsplit(address).path):
            return match.group(0)
        return 'href="%s"' % address

    return _BODY_LINK.sub(prefixed, html)


def _guide_url(version, slug):
    """Guide url without a language prefix, the slug names the language."""
    with translation.override(settings.LANGUAGE_CODE):
        if version != 'dofus3':
            try:
                return reverse('%s:guide' % version, args=[slug])
            except NoReverseMatch:
                pass
        return reverse('guide', args=[slug])


CLASS_GUIDES = ('choosing-your-class', 'which-element-for-my-class')
LEVEL_GUIDE = 'what-to-wear-at-each-level'
MIN_SPLIT_LENGTH = 2400
MIN_SPLIT_SECTIONS = 4


def split_body(body):
    """(top, rest) cut at the h2 nearest the middle, (body, '') if too short."""
    body = body or ''
    starts = [index for index in range(len(body))
              if body.startswith('<h2', index)]
    if len(body) < MIN_SPLIT_LENGTH or len(starts) < MIN_SPLIT_SECTIONS:
        return body, ''
    middle = len(body) // 2
    # Never at the first or last heading
    cut = min(starts[1:-1], key=lambda index: abs(index - middle))
    return body[:cut], body[cut:]


def guides(request, char_id=0):
    language = get_language() or 'en'
    game_version = getattr(request, 'game_version', 'dofus3')
    # Canonical from the URL prefix, not the active language
    prefixe, _reste = split_language_prefix(request.path_info)
    canonical_url = _absolute_versioned_url(
        '/guides/', game_version, language=prefixe.lstrip('/'))
    cards = guides_content.list_guides(language, game_version)
    for card in cards:
        version = guides_content.guide_canonical_version(card['key'], game_version)
        card['canonical_url'] = SITE_URL + _guide_url(version, card['slug'])
    return set_response(
        request,
        'chardata/guides.html',
        {'request': request,
         'user': request.user,
         'char_id': char_id,
         'canonical_url': canonical_url,
         'guides': cards})


def guide(request, slug, char_id=0):
    game_version = getattr(request, 'game_version', 'dofus3')

    # The slug names the language, crawlers send no Accept-Language
    key, url_language = guides_content.resolve_slug(slug)
    if key is None:
        # Old guide key from before the localised slugs
        key, url_language = slug, get_language() or 'en'
    if url_language != (get_language() or 'en'):
        translation.activate(url_language)

    data = guides_content.get_guide(key, url_language, game_version)
    if data is None:
        raise Http404("Unknown guide")

    # Version-specific guides are canonical under their own version
    canonical_version = guides_content.guide_canonical_version(key, game_version)
    canonical_url = SITE_URL + _guide_url(
        canonical_version, data['slug'])
    # The language flags and the redirect keep the reader's version
    alternate_urls = {
        language: SITE_URL + _guide_url(game_version, other_slug)
        for language, other_slug in data['alternates'].items()
    }
    redirect_to = redirect_target_for_user(request, url_language,
                                           alternate_urls)
    if redirect_to:
        return mark_varies_on_cookie(redirect(redirect_to))

    body_top, body_rest = split_body(add_language_prefix(
        add_version_prefix(data.get('body'), game_version), url_language))
    head_title, head_desc = guides_content.head_title_and_desc(
        data['key'], url_language, game_version, canonical_version)
    worn_ranges = (most_worn_by_range(game_version, url_language)
                   if data['key'] == LEVEL_GUIDE else [])
    worn_title, worn_note = worn_words(url_language)
    return set_response(
        request,
        'chardata/guide.html',
        {'request': request,
         'user': request.user,
         'char_id': char_id,
         'guide': data,
         'head_title': head_title,
         'results_title': guides_content.results_title(head_title, game_version),
         'head_desc': head_desc,
         'guide_body_top': body_top,
         'guide_body_rest': body_rest,
         'canonical_url': canonical_url,
         'home_url': _absolute_versioned_url('/'),
         'hub_url': _absolute_versioned_url('/guides/', canonical_version),
         'class_galleries': (class_galleries(game_version)
                             if data['key'] in CLASS_GUIDES else []),
         'level_galleries': (level_galleries(game_version)
                             if data['key'] == LEVEL_GUIDE else []),
         'worn_ranges': worn_ranges,
         'worn_title': worn_title,
         'worn_note': worn_note,
         'alternate_urls': alternate_urls,
         # A page canonical elsewhere belongs to no hreflang group
         'hreflang_urls': alternate_urls if canonical_version == game_version else {},
         'other_guides': [g for g in guides_content.list_guides(
                              url_language, game_version)
                          if g['key'] != key]})
