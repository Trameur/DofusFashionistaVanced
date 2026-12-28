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

"""The Wakfu set a build stores, and the memory that keeps one per set of choices."""

import copy
import functools
import hashlib
import logging
import pickle
import zlib

from chardata.char_blobs import read_char_blob
from chardata.data_versions import current_data_version
from chardata.models import SolutionMemory
from chardata.solution_memory import memory_hash
from fashionistapulp import wakfu_criteria, wakfu_defense, wakfu_solve, wakfu_sublimations
from fashionistapulp.wakfu_stats import OUT_OF_COMBAT_CAPS

logger = logging.getLogger(__name__)

KIND = 'wakfu'
SEARCH, CLOSEST, EDITED, IMPORTED = 'search', 'closest', 'edited', 'imported'
UNLOCKS_KEPT = 5
EARLIER_KEPT = 15
# The solver's totals hold the base value of these only
BASE_COUNTED = frozenset(name.lower() for name in OUT_OF_COMBAT_CAPS)


class WakfuSolution:
    """Plain values only, so an old one always reads back. item_per_slot is the name every
    reader of a stored set uses."""
    item_per_slot = {}
    level = class_id = preset = value = seconds = status = settled_by = None
    elements = passives = states = spread = set_tiers = casts = unlocks = shortfalls = ()
    levels = runes = sublimations = specials = aptitudes = unspent = totals = {}
    sheet_totals = base = left_out = {}
    settled = crashed = order_unsure = enchanted = False
    passive_slots = rounds = unlock_count = life = sheet_life = legacy_left_out = 0
    damage = damage_top = damage_floor = turn_damage = movement = None
    battleground = False
    # Times the Standard search the set was looked for, or withstood
    scale = 1
    key = data_version = origin = None
    # The sets the pieces were swapped from, None outside of a swap; see with_earlier
    earlier = None
    # The off-hand a two-handed weapon took the place of
    pushed_out = None

    def __init__(self, **facts):
        for name, fact in facts.items():
            if not hasattr(type(self), name):
                raise TypeError('no field %r' % name)
            setattr(self, name, fact)

    @property
    def proven(self):
        """What get_solver_facts reads: a proof covers the last round alone, not the set."""
        return False if self.status else None


def _left_out(structure, level, choices, result):
    """What the figures do not count: spell ids, aptitude ids and whole systems."""
    turn = result.turn
    rows = turn.dropped if turn else ()
    mechanics = turn.unmodelled if turn else ()
    block = wakfu_sublimations.load()
    priced = tuple(sorted(wakfu_solve.priced_aptitudes(result.turn_model)))
    systems = []
    if block is None or result.sublimation_mode in (None, wakfu_sublimations.NONE):
        systems.append('sublimations')
    if block is None or result.passive_mode in (None, wakfu_sublimations.NONE):
        systems.append('passives')
    if not result.runes:
        systems.append('runes')
    if result.aptitude_mode is None:
        systems.append('aptitudes')
    return {
        'spells': sorted({row[0] for row in rows}
                         | {spell for ids, _key, _detail in mechanics for spell in ids}),
        'aptitudes': [] if result.aptitude_mode is None else unpriced(
            result.aptitudes, priced),
        'priced': priced,
        'systems': systems,
    }


def unpriced(aptitudes, priced):
    """The aptitudes that hold points the search gave no worth to."""
    return sorted(ident for ident in wakfu_solve.UNVALUED_APTITUDES
                  if ident in aptitudes and ident not in priced)


def player_total(structure, level, class_id, totals, key):
    """A total as the player reads it, the class's base value included."""
    if key == 'hp':
        return wakfu_defense.life(level, totals)
    base = (0 if key in BASE_COUNTED else
            wakfu_criteria.base_values(structure, class_id).get(key, (0, 0))[0])
    return totals.get(key, 0) + base


def missed_minimums(structure, level, choices, totals):
    """[(stat key, asked, reached)] of the minimums the totals do not keep."""
    found = []
    for key, asked in sorted(choices.minimums.items()):
        reached = player_total(structure, level, choices.class_id, totals, key)
        if reached < asked:
            found.append((key, asked, reached))
    return tuple(found)


def _base_beside(structure, class_id):
    return {key: low for key, (low, _high) in
            wakfu_criteria.base_values(structure, class_id).items()
            if low and key != 'hp' and key not in BASE_COUNTED}


def plain_runes(runes):
    return {position: tuple((one.rune, one.colour, one.tier, one.value, one.doubled)
                            for one in sockets)
            for position, sockets in runes.items()}


def plain_states(states):
    return tuple(
        (('passive', name[1]) if isinstance(name, tuple) else ('state', name),
         report.summed, report.counted, report.cap, bool(report.condition), dict(report.lines))
        for name, report in sorted(states.items(), key=lambda one: str(one[0])))


def from_result(structure, level, choices, key, result, damage=None, origin=SEARCH):
    """The WakfuSolution of a wakfu_solve.WakfuResult that holds a set."""
    worn, turn, model = result.worn, result.turn, result.model
    return WakfuSolution(
        item_per_slot={position: item.id for position, item in worn.items()},
        level=level, class_id=choices.class_id, preset=choices.preset,
        elements=tuple(choices.elements), movement=choices.movement,
        battleground=choices.battleground,
        value=result.value, seconds=result.seconds, rounds=result.rounds,
        status=result.status, settled=bool(result.settled), settled_by=result.settled_by,
        crashed=bool(model.crashed), damage=damage, damage_top=model.damage_top,
        damage_floor=model.damage_floor,
        levels=dict(result.levels),
        runes=plain_runes(result.runes),
        sublimations={position: tuple(row[:3])
                      for position, row in result.sublimations.items()},
        specials={position: tuple(row) for position, row in result.specials.items()},
        states=plain_states(result.states),
        aptitudes=dict(result.aptitudes), unspent=dict(result.unspent),
        passives=tuple(result.passives), passive_slots=result.passive_slots,
        set_tiers=tuple(result.set_tiers),
        totals=dict(result.totals), sheet_totals=dict(result.sheet_totals),
        base=_base_beside(structure, choices.class_id),
        life=wakfu_defense.life(level, result.totals),
        sheet_life=wakfu_defense.life(level, result.sheet_totals),
        spread=tuple((position, item.id, stat, number, tuple(elements)) for
                     position, item, stat, number, elements in result.build.spread_lines(worn)),
        casts=tuple(turn.casts) if turn else (),
        turn_damage=turn.damage if turn else None,
        left_out=_left_out(structure, level, choices, result),
        order_unsure=bool(result.warnings),
        unlocks=tuple((ident, dict(needs)) for ident, needs in
                      result.state_unlocks[:UNLOCKS_KEPT]),
        unlock_count=len(result.state_unlocks),
        legacy_left_out=result.legacy_left_out,
        shortfalls=missed_minimums(structure, level, choices, result.totals),
        key=key, data_version=current_data_version(KIND), origin=origin)


def beats(new, old):
    """Whether a set of the same choices is worth more than another: a damage role compares
    values only between sets that keep the damage floor."""
    if old is None:
        return True
    if new.value is None or old.value is None:
        return old.value is None and new.value is not None
    if new.damage_floor and new.damage is not None and old.damage is not None:
        least = (1 - new.damage_floor) * max(new.damage_top or 0, old.damage_top or 0)
        held = [one.damage >= least * (1 - 1e-9) for one in (new, old)]
        if held == [False, False]:
            return new.damage > old.damage
        if held[0] != held[1]:
            return held[0]
    return new.value > old.value + 1e-9


def with_top_of(kept, other):
    """The set kept, a copy when the search of the other one saw more damage: it takes that top,
    or the floor of the next search would be under the one the two were compared on."""
    if (other.damage_top or 0) <= (kept.damage_top or 0):
        return kept
    raised = copy.copy(kept)
    raised.damage_top = other.damage_top
    return raised


def _pieces(worn):
    return tuple(sorted(worn.items()))


def with_earlier(solution, changes=None):
    """The earlier sets of the one that takes the place of solution, which joins them with the
    player's changes to it. The first set of all stays, the others go from the oldest."""
    bare = copy.copy(solution)
    bare.earlier = None
    pieces = _pieces(solution.item_per_slot)
    kept = [one for one in solution.earlier or () if one[0] != pieces]
    first = (solution.earlier or ((pieces,),))[0][0] == pieces
    kept.insert(0 if first else len(kept),
                (pieces, zlib.compress(pickle.dumps((bare, changes)))))
    return tuple(kept[:1] + kept[1:][-EARLIER_KEPT:])


def earlier_set(solution, worn):
    """(the set of those pieces among solution and the ones before it, the player's changes to
    it), (None, None) when it wore them never."""
    pieces = _pieces(worn)
    if _pieces(solution.item_per_slot) == pieces:
        return solution, None
    return next((pickle.loads(zlib.decompress(held)) for known, held in solution.earlier or ()
                 if known == pieces), (None, None))


def read(char):
    """The build's WakfuSolution, None when it holds none or it does not read back."""
    found = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    return found if isinstance(found, WakfuSolution) else None


@functools.lru_cache(maxsize=1)
def _rules_stamp():
    """Changes with the states and passives the solver reads, which can be corrected without a
    new game version."""
    block = wakfu_sublimations.load()
    if block is None:
        return ''
    with open(block.__file__, 'rb') as source:
        return hashlib.sha256(source.read()).hexdigest()[:16]


#: Add one when a corrected search has to answer again for the choices it already answered
SOLVER_REVISION = 2


class WakfuMemory:
    """SolutionMemory rows of Wakfu. The rows of the Dofus games share the table, so each
    row carries its own name and a row without it is a miss."""

    @staticmethod
    def row_hash(name):
        digest = hashlib.sha256(name.encode('utf-8')).digest()
        return memory_hash(int.from_bytes(digest[:8], 'big', signed=True))

    @staticmethod
    def name(key, kind=SEARCH):
        return '%s %s %s %s %s' % (KIND, kind, key, _rules_stamp(), SOLVER_REVISION)

    def _read(self, row, name):
        held = read_char_blob(row.stored, None, 'memoized solution') if row else None
        if (isinstance(held, tuple) and len(held) == 2 and held[0] == name
                and isinstance(held[1], WakfuSolution)):
            return held[1]
        return None

    def get(self, key, kind=SEARCH):
        name = self.name(key, kind)
        return self._read(
            SolutionMemory.objects.filter(input_hash=self.row_hash(name)).first(), name)

    def keep_better(self, key, solution, kind=SEARCH):
        name = self.name(key, kind)
        row = SolutionMemory.objects.filter(input_hash=self.row_hash(name)).first()
        held = self._read(row, name)
        if row is not None and held is None:
            logger.warning('a solution memory row is not the Wakfu one expected, left alone')
            return
        if held is not None:
            best, solution = with_top_of(held, solution), with_top_of(solution, held)
            if not beats(solution, best):
                if solution.scale <= held.scale and best is held:
                    return
                best.scale, solution = max(solution.scale, held.scale), best
        if solution.earlier is not None or solution.pushed_out is not None:
            solution = copy.copy(solution)
            solution.earlier = solution.pushed_out = None
        SolutionMemory.objects.update_or_create(
            input_hash=self.row_hash(name),
            defaults={'input': name.encode('utf-8'), 'stored': pickle.dumps((name, solution))})


MEMORY = WakfuMemory()
