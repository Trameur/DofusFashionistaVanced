# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The pages of a High or Max search: start it, wait for it, read where it landed."""
from django.http import HttpResponseRedirect, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from chardata.long_search import (ACTIVE, ENDED, ahead_of, answered_at_once, enqueue, expire,
                                  hand_failure_to, latest, state_of, touch)
from chardata.models import LongSearch
from chardata.search_effort import chosen_level, scale_of
from chardata.util import (build_section_url, get_char_or_raise, remove_cache_for_char,
                           set_response, version_reverse)


def _no_store(response):
    response['Cache-Control'] = 'no-store'
    return response


def _budget(char, job):
    from chardata.fashion_action import solve_budget_seconds
    return solve_budget_seconds(char) * job.scale


def long_start(request, char):
    """The page that starts the build's High or Max search, None when the solve runs in the request."""
    level = chosen_level(request)
    scale = scale_of(level)
    if scale <= 1 or answered_at_once(request, char, scale):
        return None
    job = latest(char)
    if job is not None and job.state in ACTIVE:
        return _no_store(HttpResponseRedirect(version_reverse(request, 'long_search_wait', char.id)))
    return _no_store(set_response(request, 'chardata/long_search_start.html',
                                  {'request': request, 'user': request.user, 'char_id': char.id,
                                   'level': level, 'noindex': True,
                                   'start_url': version_reverse(request, 'long_search_start',
                                                                char.id)},
                                  char))


@require_POST
def start_long_search(request, char_id):
    from chardata.fashion_action import solve_now
    char = get_char_or_raise(request, char_id)
    level = request.POST.get('level')
    scale = scale_of(level)
    job = None
    if scale > 1 and not answered_at_once(request, char, scale):
        job = enqueue(request, char, level, scale)
    if job is None:
        return solve_now(request, char_id, char)
    return _no_store(HttpResponseRedirect(version_reverse(request, 'long_search_wait', char.id)))


@require_GET
def long_search_wait(request, char_id):
    char = get_char_or_raise(request, char_id)
    job = latest(char)
    if job is None:
        return HttpResponseRedirect(build_section_url(request, char.id))
    expire()
    job.refresh_from_db()
    touch(job)
    if job.state not in ACTIVE and job.state not in ENDED:
        return _no_store(HttpResponseRedirect(version_reverse(request, 'long_search_result',
                                                              char.id)))
    context = {'request': request, 'user': request.user, 'char_id': char.id, 'noindex': True,
               'state': job.state, 'level': job.level, 'ahead': ahead_of(job),
               'budget': _budget(char, job),
               'start_url': version_reverse(request, 'long_search_start', char.id),
               'state_url': version_reverse(request, 'long_search_state', char.id),
               'result_url': version_reverse(request, 'long_search_result', char.id),
               'build_url': build_section_url(request, char.id)}
    return _no_store(set_response(request, 'chardata/long_search_wait.html', context, char))


@require_GET
def long_search_state(request, char_id):
    char = get_char_or_raise(request, char_id)
    job = latest(char)
    if job is None:
        return _no_store(JsonResponse({'state': 'failed', 'ahead': 0, 'elapsed': 0, 'budget': 0}))
    return _no_store(JsonResponse(state_of(job, _budget(char, job))))


@require_GET
def long_search_result(request, char_id):
    char = get_char_or_raise(request, char_id)
    job = latest(char)
    if job is None:
        return HttpResponseRedirect(build_section_url(request, char.id))
    touch(job)
    if job.state in ACTIVE or job.state in ENDED:
        return _no_store(HttpResponseRedirect(version_reverse(request, 'long_search_wait',
                                                              char.id)))
    remove_cache_for_char(char.id)
    if job.state == LongSearch.FOUND:
        return _no_store(HttpResponseRedirect(version_reverse(request, 'solution_2', char.id)))
    hand_failure_to(request, char, job)
    return _no_store(HttpResponseRedirect(version_reverse(request, 'infeasible', char.id)))
