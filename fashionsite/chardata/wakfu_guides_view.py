# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Wakfu guides hub, guide pages and credits page."""

from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import translation

from chardata import wakfu_credits, wakfu_guides_content
from chardata.encyclopedia_view import _absolute_versioned_url
from chardata.url_language import (SITE_URL, mark_varies_on_cookie, redirect_target_for_user,
                                   split_language_prefix)
from chardata.util import set_response

VERSION = 'wakfu'


def _language():
    return translation.get_language() or 'en'


def _hub_canonical(request, path):
    prefix, _rest = split_language_prefix(request.path_info)
    return _absolute_versioned_url(path, VERSION, language=prefix.lstrip('/'))


def guide_url(slug):
    """Return the guide URL without a language prefix. The slug selects the language."""
    with translation.override(settings.LANGUAGE_CODE):
        return SITE_URL + reverse('wakfu:guide', args=[slug])


def guides(request):
    return set_response(request, 'chardata/wakfu/guides.html', {
        'canonical_url': _hub_canonical(request, '/guides/'),
        'guides': [dict(guide, url=guide_url(guide['slug']))
                   for guide in wakfu_guides_content.list_guides(_language())]})


def guide(request, slug):
    key, language = wakfu_guides_content.resolve_slug(slug)
    if key is None:
        raise Http404('Unknown guide')
    if language != _language():
        translation.activate(language)
    alternates = {code: guide_url(other)
                  for code, other in wakfu_guides_content.alternate_slugs(key).items()}
    redirect_to = redirect_target_for_user(request, language, alternates)
    if redirect_to:
        return mark_varies_on_cookie(redirect(redirect_to))
    return set_response(request, 'chardata/wakfu/guide.html', {
        'guide': wakfu_guides_content.get_guide(key, language),
        'canonical_url': alternates[language],
        'alternate_urls': alternates,
        'other_guides': [other for other in wakfu_guides_content.list_guides(language)
                         if other['key'] != key]})


def credits(request):
    return set_response(request, 'chardata/wakfu/credits.html', {
        'canonical_url': _hub_canonical(request, '/credits/'),
        'sources': wakfu_credits.sources(_language())})
