# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

import collections
import logging
import time

import pulp
from chardata import fashion_action, wakfu_build_options, wakfu_enchant, wakfu_solution
from chardata.data_versions import current_data_version
from chardata.models import Char
from chardata.solution import set_minimal_solution
from chardata.wakfu_items import left_out
from chardata.wakfu_solution import CLOSEST, EDITED, MEMORY, SEARCH
from django.db import transaction
from django.utils import timezone
from fashionistapulp import (wakfu_closest, wakfu_companions, wakfu_model, wakfu_presets,
                             wakfu_solve, wakfu_value)
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_slots import (BLOCKED_BY_TWO_HANDED, EXCLUSIVE_PROPERTIES,
                                         TWO_HANDED_FLAG)

logger = logging.getLogger(__name__)

GAME_VERSION = 'wakfu'
# solve_build may pass its own seconds by the damage floor's, and the page still has to go out
SEARCH_SECONDS = 85
OVERRUN_SECONDS = wakfu_value.rule('damage_floor_seconds') + 2
LEAST_SECONDS = 10
GO_ON_SECONDS = 30
CHANGE_SECONDS = 30
NEAREST_SECONDS = 30
# A closest set costs two searches, the totals then the set
CLOSEST_LEAST_SECONDS = 45

INFEASIBLE, TIME, CHOICES, CRASH = 'infeasible', 'time', 'choices', 'crash'
CAUSES = (INFEASIBLE, TIME, CHOICES, CRASH)
# Any other solver status proves nothing
CAUSE_OF = {wakfu_model.TIME_LIMIT: TIME, wakfu_model.INFEASIBLE: INFEASIBLE}


class NoSet(Exception):

    def __init__(self, cause, seconds=0):
        super().__init__(cause)
        self.cause = cause
        self.seconds = seconds


class Search:

    def __init__(self, char):
        self.char = char
        self.level = char.level
        self.structure = get_structure(GAME_VERSION)
        self.choices = wakfu_build_options.read(char)
        try:
            if self.choices is None:
                raise ValueError('no choices')
            wakfu_build_options.check(self.structure, self.level, self.choices)
            self.arguments = wakfu_build_options.solve_arguments(
                self.structure, self.level, self.choices)
        except ValueError as error:
            logger.info('the choices of char %s are refused: %s', char.pk, error)
            raise NoSet(CHOICES) from error
        out = left_out(char, self.choices)
        if out:
            self.arguments['forbidden'] = tuple(sorted(out.union(self.arguments['forbidden'])))
        self.key = wakfu_build_options.solve_key(self.arguments)

    def run(self, deadline, longest=SEARCH_SECONDS, origin=SEARCH, **changes):
        fashion_action._no_solver_here()
        seconds = min(longest, deadline - time.monotonic() - OVERRUN_SECONDS)
        if seconds < LEAST_SECONDS:
            raise NoSet(TIME)
        started = time.monotonic()
        try:
            result = wakfu_solve.solve_build(
                self.structure, seconds=seconds, **{**self.arguments, **changes})
        except (wakfu_solve.WakfuIllegalSet, wakfu_value.SolverCrashed) as error:
            logger.exception('the Wakfu search of char %s failed', self.char.pk)
            raise NoSet(CRASH, time.monotonic() - started) from error
        except ValueError as error:
            logger.info('the solver refuses the choices of char %s: %s', self.char.pk, error)
            raise NoSet(CHOICES) from error
        if result.worn is None:
            raise NoSet(CAUSE_OF.get(result.reason, CRASH), result.seconds)
        if not result.worn and origin != EDITED:
            raise NoSet(INFEASIBLE, result.seconds)
        return wakfu_solution.from_result(self.structure, self.level, self.choices, self.key,
                                          result, self._damage(result), origin)

    def _damage(self, result):
        if result.model.damage_floor is None:
            return None
        choices = self.choices
        role = wakfu_presets.role(choices.class_id, choices.preset, choices.elements,
                                  self.level, choices.content)
        if choices.movement is not None:
            role = role._replace(movement=choices.movement)
        return wakfu_value.DamageFloor(result.model.damage_floor, role, self.level,
                                       result.turn_model).damage(result.totals)


def key_now(char):
    try:
        return Search(char).key
    except NoSet:
        return None


def closest_key(key, choices):
    return ' '.join((key, *sorted(choices.proposed)))


def is_finished(solution):
    return bool(solution.settled and solution.status == wakfu_model.PROVEN
                and not solution.crashed)


def answers(held, scale):
    return held is not None and (held.scale >= scale or is_finished(held))


def answered(char, scale):
    key = key_now(char)
    return key is None or answers(MEMORY.get(key), scale)


def _first_set(asked, deadline, ends, longest=SEARCH_SECONDS):
    try:
        return asked.run(deadline, longest=longest)
    except NoSet as none:
        left = ends - time.monotonic()
        if none.cause != TIME or left < GO_ON_SECONDS:
            raise
    return asked.run(deadline, longest=left)


def _from_set(solution):
    return {'point': collections.Counter(solution.totals), 'damage_top': solution.damage_top}


def _go_on(asked, deadline, scale, held):
    ends = time.monotonic() + SEARCH_SECONDS * scale
    best = first = held if held is not None else _first_set(asked, deadline, ends)
    while not is_finished(best) and ends - time.monotonic() >= GO_ON_SECONDS:
        try:
            found = asked.run(deadline, longest=ends - time.monotonic(),
                              **_from_set(best))
        except NoSet as none:
            if best is first and none.cause in (TIME, CRASH):
                return best
            break
        if not wakfu_solution.beats(found, best):
            best = wakfu_solution.with_top_of(best, found)
            break
        best = found
    best.scale = scale
    return best


def search(asked, deadline, fresh=False, scale=1):
    held = MEMORY.get(asked.key)
    if not fresh and answers(held, scale):
        return held
    try:
        if scale < 1:
            found = _first_set(asked, deadline, deadline, SEARCH_SECONDS * scale)
        elif scale == 1:
            found = asked.run(deadline)
        else:
            found = _go_on(asked, deadline, scale, None if fresh else held)
    except NoSet as none:
        if held is None or none.cause not in (TIME, CRASH):
            raise
        return held
    if scale <= 1:
        found.scale = scale
    if held is not None:
        held, found = (wakfu_solution.with_top_of(held, found),
                       wakfu_solution.with_top_of(found, held))
    MEMORY.keep_better(asked.key, found)
    return held if held is not None and wakfu_solution.beats(held, found) else found


def search_on(asked, stored, deadline):
    found = asked.run(deadline, **_from_set(stored))
    found.scale = stored.scale
    if not wakfu_solution.beats(found, stored):
        same = (found.item_per_slot == stored.item_per_slot
                and not wakfu_solution.beats(stored, found))
        kept = found if same else wakfu_solution.with_top_of(stored, found)
        if (found.damage_top or 0) > (stored.damage_top or 0):
            MEMORY.keep_better(asked.key, kept)
        return kept, False
    MEMORY.keep_better(asked.key, found)
    return found, True


def _reachable(asked, deadline, **changes):
    """The minimums the setup page proposed give way first."""
    minimums = asked.arguments['minimums']
    typed = tuple(sorted(set(minimums) - set(asked.choices.proposed)))
    reachable, reason = None, wakfu_model.INFEASIBLE
    for firm in ((typed, ()) if 0 < len(typed) < len(minimums) else ((),)):
        if reachable is None and reason == wakfu_model.INFEASIBLE:
            seconds = min(NEAREST_SECONDS, (deadline - time.monotonic()) / 3)
            reachable, reason = wakfu_closest.nearest_minimums(
                asked.structure, seconds=seconds, firm=firm, **{**asked.arguments, **changes})
    return reachable, reason


def closest(asked, deadline):
    key = closest_key(asked.key, asked.choices)
    held = MEMORY.get(key, CLOSEST)
    if held is not None:
        return held
    if not asked.arguments['minimums']:
        raise NoSet(INFEASIBLE)
    try:
        reachable, reason = _reachable(asked, deadline)
    except pulp.PulpSolverError as error:
        logger.exception('the closest search of char %s failed', asked.char.pk)
        raise NoSet(CRASH) from error
    except ValueError as error:
        logger.info('the solver refuses the choices of char %s: %s', asked.char.pk, error)
        raise NoSet(CHOICES) from error
    if reachable is None:
        raise NoSet(CAUSE_OF.get(reason, CRASH))
    found = asked.run(deadline, origin=CLOSEST, minimums=reachable)
    MEMORY.keep_better(key, found, CLOSEST)
    return found


def _flags(structure, item_id):
    item = structure.get_item_by_id(item_id)
    return set(item.flags or ()) if item is not None and not item.removed else None


def _off_hand_back(structure, stored, worn):
    flags = _flags(structure, stored.pushed_out)
    if flags is None or BLOCKED_BY_TWO_HANDED in worn:
        return None
    others = set().union(*(_flags(structure, ident) or () for ident in worn.values()))
    if TWO_HANDED_FLAG in others or flags & others & set(EXCLUSIVE_PROPERTIES.values()):
        return None
    return stored.pushed_out


def with_piece(structure, stored, position, item_id):
    worn = {place: ident for place, ident in stored.item_per_slot.items()
            if not getattr(structure.get_item_by_id(ident), 'removed', True)}
    worn.pop(position, None)
    if item_id is not None:
        worn[position] = item_id
        item = structure.get_item_by_id(item_id)
        if TWO_HANDED_FLAG in (item.flags or ()):
            worn.pop(BLOCKED_BY_TWO_HANDED, None)
    back = _off_hand_back(structure, stored, worn) if position != BLOCKED_BY_TWO_HANDED else None
    if back is not None:
        worn[BLOCKED_BY_TWO_HANDED] = back
    return worn


def _levels_kept(asked, stored, worn):
    found = {}
    for ident in worn.values():
        item = asked.structure.get_item_by_id(ident)
        cap = getattr(item, 'level_cap', None)
        if ident in stored.levels and cap is not None and asked.arguments[
                'pet_level' if item.level_slot == wakfu_companions.PET else 'mount_level'] is None:
            found[ident] = min(stored.levels[ident], cap)
    return {**found, **(asked.arguments['item_levels'] or {})}


def _around(asked, stored, worn, deadline):
    kept = set(worn.values())
    pieces = {
        'allow_legacy': True,
        'item_levels': _levels_kept(asked, stored, worn),
        'locked': tuple((ident, place) for place, ident in sorted(worn.items())),
        'forbidden': tuple(sorted(item.id for item in asked.structure.get_items_list()
                                  if item.id not in kept))}
    ends = min(deadline, time.monotonic() + CHANGE_SECONDS + OVERRUN_SECONDS)
    if asked.arguments['minimums']:
        try:
            reachable = _reachable(asked, ends, **pieces)[0]
            if reachable is not None:
                return asked.run(ends, origin=EDITED, minimums=reachable, **pieces)
        except (NoSet, pulp.PulpSolverError, ValueError) as error:
            logger.info('the pieces of char %s are searched without its minimums: %s',
                        asked.char.pk, error)
    return asked.run(deadline, longest=CHANGE_SECONDS, origin=EDITED, minimums=None, **pieces)


def worn_before(asked, stored, worn):
    found = wakfu_solution.earlier_set(stored, worn)[0]
    if found is not None and (found.level, found.class_id, found.data_version) == (
            asked.level, asked.choices.class_id, current_data_version(GAME_VERSION)):
        return found
    return None


def change_piece(asked, stored, position, item_id, deadline):
    worn = with_piece(asked.structure, stored, position, item_id)
    found = worn_before(asked, stored, worn)
    if found is None:
        back = (position != BLOCKED_BY_TWO_HANDED and BLOCKED_BY_TWO_HANDED in worn
                and BLOCKED_BY_TWO_HANDED not in stored.item_per_slot)
        try:
            found = _around(asked, stored, worn, deadline)
        except NoSet as none:
            if not back or none.cause not in (INFEASIBLE, CHOICES):
                raise
            del worn[BLOCKED_BY_TWO_HANDED]
            found = _around(asked, stored, worn, deadline)
        # The other pieces come from the older choices, so the page still says they changed
        found.key = stored.key
    found.earlier = stored.earlier or ()
    two_handed = any(TWO_HANDED_FLAG in _flags(asked.structure, ident)
                     for ident in worn.values())
    found.pushed_out = (stored.item_per_slot.get(BLOCKED_BY_TWO_HANDED) or stored.pushed_out
                        if two_handed else None)
    return found


def write(char, solution):
    if solution.earlier is not None:
        wakfu_enchant.swap(char, solution)
    elif solution.origin != EDITED:
        wakfu_enchant.carry(char, solution)
    char.solved_version = solution.data_version or ''
    char.solved_time = timezone.now()
    set_minimal_solution(char, solution)


def still_asked(char, key):
    current = Char.objects.filter(pk=char.pk, owner_id=char.owner_id, deleted=False).first()
    return current is not None and key_now(current) == key


def keep(char, solution, replacing=None, key=None):
    with transaction.atomic():
        current = Char.objects.select_for_update().filter(pk=char.pk, deleted=False).first()
        if (current is None or current.owner_id != char.owner_id
                or replacing is not None and bytes(current.minimal_solution) != replacing
                or key is not None and key_now(current) != key):
            logger.info('the build of char %s changed during its search, which is dropped',
                        char.pk)
            return False
        write(current, solution)
    return True
