# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The JSON answers that search a turn: a quick one at once, a slow one alone on the host and in several requests if it has to."""
import contextlib

from django.http import JsonResponse

from chardata.middleware import looks_like_a_robot
from chardata.solver_slots import (CLIENT_WINDOW, SolverRefused, TOO_MANY, count_fight, fight_turn,
                                   fights_left)
from chardata.turn_limits import QUICK_CPU_SECONDS, REQUEST_CPU_SECONDS, SearchStopped, at_most, until

FIGHT_RETRY_SECONDS = 4


def refused_json(refused):
    """The 429 of a request that got no place: {'again': False} when the client has had its share."""
    again = refused.reason != TOO_MANY
    response = JsonResponse({'again': again}, status=429)
    response['Retry-After'] = str(FIGHT_RETRY_SECONDS if again else CLIENT_WINDOW)
    return response


@contextlib.contextmanager
def quick_searches(request, seconds):
    """This CPU of searches without a place, counted for the client as fight_turn does; one that had its share reads the kept answers alone."""
    with at_most(seconds if fights_left(request) else 0) as limit:
        try:
            yield
        finally:
            count_fight(request, limit.spent())


def answered(request, respond, nothing, robot_seconds=0):
    """respond()'s response, {'waiting': True} when the request is to be asked again, a 429 without a place; a robot gets what robot_seconds of CPU give, and nothing with 'left_out' for the others, which the page says instead of dropping its panel: some browsers of apps read as robots."""
    robot = looks_like_a_robot(request)
    try:
        with quick_searches(request, robot_seconds if robot else QUICK_CPU_SECONDS):
            return respond()
    except SearchStopped:
        if robot:
            return JsonResponse(dict(nothing, left_out=True))
    try:
        with fight_turn(request), until(REQUEST_CPU_SECONDS):
            return respond()
    except SearchStopped:
        return JsonResponse({'waiting': True})
    except SolverRefused as refused:
        return refused_json(refused)
