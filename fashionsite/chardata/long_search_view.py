# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The pages of a queued search: start it, wait for it, read where it landed."""
from django.http import HttpResponseRedirect, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from chardata.long_search import (ACTIVE, CLOSED, CLOSEST, CONTINUE, ENDED, SOLVE, ahead_of,
                                  answered_at_once, expire, hand_failure_to, job_args, latest,
                                  queue, queue_open, state_of, touch)
from chardata.models import LongSearch
from chardata.search_effort import DEFAULT_EFFORT, chosen_level, scale_of
from chardata.search_extension import EXTENSION_SECONDS
from chardata.util import (build_section_url, get_char_or_raise, remove_cache_for_char,
                           set_response, version_reverse)


def _no_store(response):
    response['Cache-Control'] = 'no-store'
    return response


def _budget(char, job):
    from chardata.fashion_action import solve_budget_seconds
    return solve_budget_seconds(char) * job.scale


def _to_wait(request, char):
    return _no_store(HttpResponseRedirect(version_reverse(request, 'long_search_wait', char.id)))


def _queued(request, char, level, scale, kind, args, in_request):
    """The wait page of the search queued now; in_request() when the queue is closed, 429 when it refuses."""
    from chardata.solver_slots import refused_response
    job, refused = queue(request, char, level, scale, kind, args)
    if job is not None:
        return _to_wait(request, char)
    if refused == CLOSED:
        return in_request()
    return refused_response(request, char, refused)


def queued_or(request, char, kind, args, in_request):
    """A Standard search of kind queued for the build, or in_request() without a queue."""
    return _queued(request, char, DEFAULT_EFFORT, 1, kind, args, in_request)


def _long_start(request, char, level):
    job = latest(char)
    if job is not None and job.state in ACTIVE:
        return _to_wait(request, char)
    return _no_store(set_response(request, 'chardata/long_search_start.html',
                                  {'request': request, 'user': request.user, 'char_id': char.id,
                                   'level': level, 'noindex': True,
                                   'start_url': version_reverse(request, 'long_search_start',
                                                                char.id)},
                                  char))


def _solve_at(request, char, level, scale, spells=False, seed=None):
    """A remembered answer at once, else the wait page of a queued search; the solve runs in the request without a queue."""
    from chardata.fashion_action import SearchNeeded, _fashion, memory_only, solve_now

    def in_request():
        return solve_now(request, char.id, char, spells, seed)

    if not queue_open(request):
        return in_request()
    job = latest(char)
    if job is not None and job.state in ACTIVE:
        return _to_wait(request, char)
    try:
        with memory_only():
            return _fashion(request, char.id, char, spells, seed)
    except SearchNeeded:
        pass
    return _queued(request, char, level, scale, SOLVE, {'spells': spells, 'seed': seed},
                   in_request)


def search_for(request, char, spells=False, seed=None):
    """What a solve of the build answers: the start page of a High or Max search, a remembered answer, or a queued search."""
    level = chosen_level(request) if not spells and seed is None else DEFAULT_EFFORT
    scale = scale_of(level)
    if scale > 1 and not answered_at_once(request, char, scale):
        return _long_start(request, char, level)
    return _solve_at(request, char, level, scale, spells, seed)


@require_POST
def start_long_search(request, char_id):
    from chardata.fashion_action import solve_now
    char = get_char_or_raise(request, char_id)
    level = request.POST.get('level')
    scale = scale_of(level)
    if scale <= 1:
        level = DEFAULT_EFFORT
    elif not answered_at_once(request, char, scale):
        return _queued(request, char, level, scale, SOLVE, None,
                       lambda: solve_now(request, char_id, char))
    return _solve_at(request, char, level, scale)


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
    retry = {CONTINUE: 'continue_search', CLOSEST: 'find_closest_set'}.get(job.kind,
                                                                         'long_search_start')
    context = {'request': request, 'user': request.user, 'char_id': char.id, 'noindex': True,
               'state': job.state, 'level': job.level, 'ahead': ahead_of(job),
               'budget': _budget(char, job) + (EXTENSION_SECONDS if job.extended else 0),
               'fast': job.scale <= 1,
               'start_url': version_reverse(request, retry, char.id),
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
        landing = 'spells' if job_args(job).get('spells') else 'solution_2'
        return _no_store(HttpResponseRedirect(version_reverse(request, landing, char.id)))
    hand_failure_to(request, char, job)
    return _no_store(HttpResponseRedirect(version_reverse(request, 'infeasible', char.id)))
