# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Standard search stopped on time close to the best searches on once in the worker, while its lane has nothing waiting."""
import logging

from chardata.char_blobs import read_char_blob
from chardata.models import Char
from chardata.util import remove_cache_for_char

logger = logging.getLogger(__name__)

#: Largest gap, as a fraction of the set's score, a stopped search goes on from
EXTEND_GAP = 0.02
#: Longest extra search
EXTENSION_SECONDS = 60


def worth_extending(result):
    """A set from a search stopped on time, never searched on, with a known gap within EXTEND_GAP."""
    from chardata.fashion_action import search_gap
    search = getattr(result, 'search', None)
    if getattr(result, 'proven', None) is not False or not isinstance(search, dict):
        return False
    if getattr(result, 'extended', False) or search.get('rounds'):
        return False
    gap = search_gap(search)
    return gap is not None and gap <= EXTEND_GAP


def lane_is_calm(lane):
    """No queued search the lane could start instead."""
    from chardata.long_search import startable
    return not startable(lane or 0)


def extend(job, request, char):
    """Searches on once from the set the job just stored, keeping the better set; True when it did."""
    from chardata import fashion_action
    from chardata.long_search import mark_stored, this_run
    current = Char.objects.filter(pk=char.pk).first()
    if current is None or not current.minimal_solution or current.weapon_forge != char.weapon_forge:
        return False
    blob = current.minimal_solution
    minimal = read_char_blob(blob, None, 'minimal_solution', current)
    if not worth_extending(minimal):
        return False
    solve_input = fashion_action.continuation_input(request, current, minimal)
    # A model built afresh takes as long as the extra search
    if (solve_input is None or solve_input.stat_overrides
            or solve_input.options.get('temporix')):
        return False
    if not lane_is_calm(job.lane):
        return False
    if not this_run(job).update(extended=True):
        return False
    minimal.extended = True
    fashion_action._continue_search(request, current, blob, minimal, solve_input,
                                    fashion_action.deadline_in(EXTENSION_SECONDS),
                                    lambda: mark_stored(job))
    remove_cache_for_char(char.id)
    return True
