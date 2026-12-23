# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The turns a build's own page and its share card show, within the limits of the spells page: here the page comes without the figure when they stop the search."""
import contextlib

from django.utils.translation import gettext_lazy as _

from chardata.middleware import looks_like_a_robot
from chardata.solver_slots import (SolverRefused, card_fight_turn, count_fight, fight_turn, fights_left,
                                   slot_count)
from chardata.turn_limits import QUICK_CPU_SECONDS, REQUEST_CPU_SECONDS, SearchStopped, at_most, until
from chardata.turn_requests import quick_searches

TURN_UNFINISHED = _('This turn could not be computed just now. Try again in a few minutes.')

OWNERS_PER_ADDRESS = 5


@contextlib.contextmanager
def _in_place(place):
    with place, until(REQUEST_CPU_SECONDS):
        yield


@contextlib.contextmanager
def _own_searches(request):
    """The searches of the reader's own build: counted, but they wait for nobody else's."""
    left = fights_left(request, address_shares=OWNERS_PER_ADDRESS)
    with until(REQUEST_CPU_SECONDS) if left else at_most(0) as limit:
        try:
            yield
        finally:
            count_fight(request, limit.spent())


def _first_answer(search, *limits):
    """(search()'s answer, True) within the first of these limits that lets it end, else (None, False)."""
    for limit in limits:
        try:
            with limit():
                return search(), True
        except (SearchStopped, SolverRefused):
            continue
    return None, False


def turn_of_page(request, search, own=False):
    """(search()'s answer, whether there is one); own is the reader's own build. A robot takes no place."""
    if not slot_count():
        return search(), True
    if own:
        return _first_answer(search, lambda: _own_searches(request))
    limits = [lambda: quick_searches(request, QUICK_CPU_SECONDS)]
    if not looks_like_a_robot(request):
        limits.append(lambda: _in_place(fight_turn(request)))
    return _first_answer(search, *limits)


def turn_of_card(search):
    """turn_of_page for a card, whoever asks for it."""
    if not slot_count():
        return search(), True
    return _first_answer(search, lambda: at_most(QUICK_CPU_SECONDS), lambda: _in_place(card_fight_turn()))
