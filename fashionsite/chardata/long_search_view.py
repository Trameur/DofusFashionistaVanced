# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The pages of a queued search: start it, wait for it, read where it landed."""
from django.http import HttpResponseRedirect, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from chardata.long_search import (ACTIVE, CHANGE, CLOSED, CLOSEST, CONTINUE, ENDED, SOLVE,
                                  WAKFU, active_search, ahead_of, answered_at_once, expire,
                                  hand_failure_to, job_args, latest, queue, queue_open, state_of, touch)
from chardata.models import LongSearch
from chardata.search_effort import DEFAULT_EFFORT, EFFORT_BY_KEY, chosen_level, scale_of
from chardata.search_extension import EXTENSION_SECONDS
from chardata.util import (build_section_url, get_char_or_raise, remove_cache_for_char,
                           set_response, version_reverse)


# Query of the result page of a search that ran as Standard because no longer one could start
SHORTER = 'done=shorter'


def _no_store(response):
    response['Cache-Control'] = 'no-store'
    return response


def _budget(char, job):
    from chardata.fashion_action import (CLOSEST_RESERVE_SECONDS, may_look_for_the_closest_set,
                                         solve_budget_seconds)
    if job.kind == CHANGE:
        from chardata.wakfu_search import CHANGE_SECONDS, OVERRUN_SECONDS
        return CHANGE_SECONDS + OVERRUN_SECONDS
    seconds = solve_budget_seconds(char) * job.scale
    if (job.kind == SOLVE and job.scale > 1 and char.game_version != WAKFU
            and may_look_for_the_closest_set(char)):
        seconds += CLOSEST_RESERVE_SECONDS
    return seconds


def _page(request, char, template, context):
    if char.game_version == WAKFU:
        return _no_store(set_response(request, 'chardata/wakfu/' + template,
                                      {**context, 'char': char}))
    return _no_store(set_response(request, 'chardata/' + template, context, char))


def _numbered(url, number):
    return '%s?search=%d' % (url, number) if number else url


def _followed(request, char):
    """(the build's search whose number the address carries, that number), else (its latest one, None)."""
    number = request.GET.get('search', '')
    if number.isdecimal():
        job = LongSearch.objects.filter(char=char, pk=number).first()
        if job is not None:
            return job, job.pk
    return latest(char), None


def _to_wait(request, char, number=None):
    return _no_store(HttpResponseRedirect(_numbered(
        version_reverse(request, 'long_search_wait', char.id), number)))


def _queued(request, char, level, scale, kind, args, in_request):
    """The wait page of the search the queue answers with, held by the response as search; in_request() when the queue is closed, 429 when it refuses."""
    from chardata.solver_slots import refused_response
    job, refused = queue(request, char, level, scale, kind, args)
    if job is not None:
        # A piece change says what it did, so its page follows it and not a later search
        response = _to_wait(request, char, job.pk if job.kind == CHANGE else None)
        response.search = job
        return response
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
    return _page(request, char, 'long_search_start.html',
                 {'request': request, 'user': request.user, 'char_id': char.id, 'level': level,
                  'noindex': True,
                  'start_url': version_reverse(request, 'long_search_start', char.id)})


def changed_page(request, char):
    """What a solve in the request answers when the build changed during it."""
    return _page(request, char, 'long_search_wait.html',
                 {'request': request, 'user': request.user, 'char_id': char.id, 'noindex': True,
                  'state': LongSearch.CHANGED, 'level': DEFAULT_EFFORT,
                  'start_url': version_reverse(request, 'long_search_start', char.id),
                  'build_url': build_section_url(request, char.id)})


def _solve_at(request, char, level, scale, spells=False, seed=None):
    """A remembered answer at once, else the wait page of a queued search; the solve runs in the request without a queue."""
    from chardata.fashion_action import SearchNeeded, _fashion, memory_only, solve_now

    def in_request():
        return solve_now(request, char.id, char, spells, seed, level=level)

    job = active_search(char)
    if job is not None:
        touch(job)
        return _to_wait(request, char)
    if not queue_open(request):
        return in_request()
    try:
        with memory_only(scale):
            return _fashion(request, char.id, char, spells, seed, level=level)
    except SearchNeeded:
        pass
    return _queued(request, char, level, scale, SOLVE, {'spells': spells, 'seed': seed},
                   in_request)


def search_for(request, char, spells=False, seed=None):
    """What a solve of the build answers: the start page of a High or Max search, a remembered answer, or a queued search."""
    from chardata.fashion_action import solve_now
    again = seed is not None and char.game_version == WAKFU
    level = chosen_level(request) if not spells and (seed is None or again) else DEFAULT_EFFORT
    scale = scale_of(level)
    if again and scale > 1:
        return _queued(request, char, level, scale, SOLVE, {'spells': spells, 'seed': seed},
                       lambda: _says_shorter(char, solve_now(request, char.id, char, spells,
                                                             seed)))
    if scale > 1 and not answered_at_once(request, char, scale):
        return _long_start(request, char, level)
    return _solve_at(request, char, level, scale, spells, seed)


def _says_shorter(char, response):
    """The redirect of a Wakfu search, told to say on its page that a Standard search answered."""
    where = response.get('Location', '')
    if char.game_version == WAKFU and where and '?' not in where:
        response['Location'] = where + '?' + SHORTER
    return response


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
                       lambda: _says_shorter(char, solve_now(request, char_id, char, level=level)))
    return _solve_at(request, char, level, scale)


@require_GET
def long_search_wait(request, char_id):
    char = get_char_or_raise(request, char_id)
    job, number = _followed(request, char)
    if job is None:
        return HttpResponseRedirect(build_section_url(request, char.id))
    expire()
    job.refresh_from_db()
    touch(job)
    if job.state not in ACTIVE and job.state not in ENDED:
        return _no_store(HttpResponseRedirect(_numbered(
            version_reverse(request, 'long_search_result', char.id), number)))
    args = job_args(job)
    retry = {CONTINUE: 'continue_search', CLOSEST: 'find_closest_set'}.get(job.kind,
                                                                         'long_search_start')
    if job.kind == SOLVE and args.get('seed') is not None:
        retry = 'search_again'
    context = {'request': request, 'user': request.user, 'char_id': char.id, 'noindex': True,
               'state': job.state, 'level': job.level, 'ahead': ahead_of(job),
               'budget': _budget(char, job) + (EXTENSION_SECONDS if job.extended else 0),
               'effort': (EFFORT_BY_KEY[job.level].label
                          if char.game_version == WAKFU and job.kind == SOLVE
                          and job.level in EFFORT_BY_KEY else None),
               'fast': job.scale <= 1, 'shorter': args.get('shorter', False),
               'start_url': (version_reverse(request, retry, char.id)
                             if job.kind != CHANGE else None),
               'state_url': _numbered(version_reverse(request, 'long_search_state', char.id),
                                      number),
               'result_url': _numbered(version_reverse(request, 'long_search_result', char.id),
                                       number),
               'build_url': build_section_url(request, char.id)}
    return _page(request, char, 'long_search_wait.html', context)


@require_GET
def long_search_state(request, char_id):
    char = get_char_or_raise(request, char_id)
    job, _number = _followed(request, char)
    if job is None:
        return _no_store(JsonResponse({'state': 'failed', 'ahead': 0, 'elapsed': 0, 'budget': 0}))
    return _no_store(JsonResponse(state_of(job, _budget(char, job))))


@require_GET
def long_search_result(request, char_id):
    char = get_char_or_raise(request, char_id)
    job, number = _followed(request, char)
    if job is None:
        return HttpResponseRedirect(build_section_url(request, char.id))
    touch(job)
    if job.state in ACTIVE or job.state in ENDED:
        return _to_wait(request, char, number)
    remove_cache_for_char(char.id)
    args = job_args(job)
    note = args.get('note') or (
        SHORTER if args.get('shorter') and char.game_version == WAKFU else '')
    note = '?' + note if note else ''
    if job.state == LongSearch.FOUND:
        if char.game_version == WAKFU and job.kind == SOLVE:
            from chardata.wakfu_solution_view import _forget_failure
            _forget_failure(request, char)
        landing = 'spells' if args.get('spells') else 'solution_2'
        return _no_store(HttpResponseRedirect(version_reverse(request, landing, char.id) + note))
    hand_failure_to(request, char, job)
    return _no_store(HttpResponseRedirect(version_reverse(request, 'infeasible', char.id) + note))
