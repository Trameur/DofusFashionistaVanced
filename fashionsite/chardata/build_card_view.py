# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The PNG card of a link-shared build."""

import logging

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse

from chardata import build_card

logger = logging.getLogger(__name__)

A_DAY = 'public, max-age=86400, s-maxage=86400'
A_WHILE = 'public, max-age=600, s-maxage=600'
A_MINUTE = 'public, max-age=60, s-maxage=60'
LANGUAGE_CODES = frozenset(code for code, _ in settings.LANGUAGES)


class NoCard(Exception):
    pass


def card_facts_for(char):
    """The author shown on the card and whether the Supporter pill goes with it."""
    from chardata.supporters import shows_badge
    from chardata.util import get_alias
    author = build_card._shown_author(get_alias(char.owner) if char.owner_id else None)
    return author, bool(author) and shows_badge(char.owner_id)


def card_urls(char, author, supporter):
    """The three card urls of a shared build in the active language, cache-busted."""
    from django.utils.translation import get_language
    from chardata.solution_view import shared_build_path
    language = (get_language() or 'en')[:2]
    if language not in LANGUAGE_CODES:
        language = 'en'
    token = build_card.card_token(char, author, supporter)
    base = shared_build_path(char)
    return {size: '%scard-%s-%s.png?v=%s' % (base, size, language, token)
            for size in build_card.SIZES}


def _best_turn(char, solution, game_version):
    """(the figure or None, whether it is the build's last word, whether a better turn may exist)."""
    from chardata.page_turn import turn_of_card
    from chardata.spells_view import _best_combo
    try:
        combo, known = turn_of_card(lambda: _best_combo(char, solution, game_version, note_without_buffs=False))
    except Exception:
        logger.exception('Failed to build the best turn of card %s', char.id)
        return None, True, False
    return (combo['total'], known, bool(combo['unfinished_note'])) if combo else (None, known, False)


def _busy():
    response = HttpResponse(status=503)
    response['Retry-After'] = '30'
    response['Cache-Control'] = 'no-store'
    response._has_been_logged = True
    return response


def _broken_key(char, token):
    return 'build-card-broken:%d:%s' % (char.pk, token)


def build_card_image(request, char_name, encoded_char_id, size, language):
    from chardata.solution import get_solution
    from chardata.util import get_char_encoded_or_raise
    from chardata import wakfu_build_card, wakfu_solution
    from chardata.wakfu_builds import is_wakfu
    if size not in build_card.SIZES or language not in LANGUAGE_CODES:
        raise Http404
    try:
        char = get_char_encoded_or_raise(encoded_char_id)
    except PermissionDenied:
        raise Http404
    game_version = getattr(request, 'game_version', 'dofus3')
    if char.game_version != game_version:
        raise Http404
    author, supporter = card_facts_for(char)
    token = build_card.card_token(char, author, supporter)
    path = build_card.card_path(char, size, language, token)
    lifetime = A_DAY if request.GET.get('v') == token else A_WHILE
    try:
        handle = open(path, 'rb')
    except OSError:
        handle = None
    if handle is not None:
        build_card.mark_read(path)
        response = FileResponse(handle, content_type='image/png')
        response['Cache-Control'] = lifetime
        return response
    if cache.get(_broken_key(char, token)):
        raise Http404

    unfinished = []

    def facts():
        if is_wakfu(char):
            stored = wakfu_solution.read(char)
            if stored is None:
                raise NoCard('no solution')
            return wakfu_build_card.card_facts(char, stored, author, supporter)
        try:
            solution = get_solution(char)
        except Exception as error:
            raise NoCard('unreadable solution') from error
        if solution is None:
            raise NoCard('no solution')
        best_turn, known, at_least = _best_turn(char, solution, game_version)
        if not known:
            unfinished.append(True)
        return build_card.card_facts(char, solution, game_version, best_turn, author, supporter, at_least)
    try:
        data = build_card.render_bounded(facts, size, language)
    except build_card.Busy:
        return _busy()
    except Exception:
        logger.warning('card %s cannot be drawn', char.id, exc_info=True)
        cache.set(_broken_key(char, token), True, build_card.BROKEN_SECONDS)
        raise Http404
    if unfinished:
        lifetime = A_MINUTE
    else:
        build_card.store(path, data, token)
    response = HttpResponse(data, content_type='image/png')
    response['Cache-Control'] = lifetime
    return response
