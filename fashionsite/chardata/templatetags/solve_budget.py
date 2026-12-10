# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The seconds a solve of a build may take, for the waiting screen."""
import logging

from django import template

register = template.Library()
logger = logging.getLogger(__name__)


@register.filter(name='solve_budget_seconds')
def solve_budget_seconds(char, request=None):
    """The build's budget, times the scale of the search level the visitor chose when request is given."""
    from chardata.fashion_action import GUARD_BUDGET_SECONDS, solve_budget_seconds as budget
    from chardata.search_effort import chosen_level, scale_of
    scale = scale_of(chosen_level(request)) if request is not None else 1
    if getattr(char, 'pk', None) is None:
        return GUARD_BUDGET_SECONDS * scale
    try:
        return budget(char) * scale
    except Exception:
        logger.exception('could not read the solve budget of char %s', char.pk)
        return GUARD_BUDGET_SECONDS * scale
