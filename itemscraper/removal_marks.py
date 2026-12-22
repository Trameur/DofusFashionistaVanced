# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The marks a class leaves on its target, each landing a hit when an AP, MP or range removal follows, when a later cast takes off the state the mark rides, or when a later cast moves the target onto the trap it is, or riding such a trap's hit, and the spells doing so, from the client's rows."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

try:
    from .caster_gauges import (CHILD_DEPTH, CLIENT_ONLY_FLAG, GIVES_STATE, REMOVES_STATE, _cast_entry, _mask, _now,
                                _run, _state_gates, _value)
    from .get_spells import CAST_EFFECT_IDS
except ImportError:
    from caster_gauges import (CHILD_DEPTH, CLIENT_ONLY_FLAG, GIVES_STATE, REMOVES_STATE, _cast_entry, _mask, _now,
                               _run, _state_gates, _value)
    from get_spells import CAST_EFFECT_IDS

# {the client's trigger: (the row's trigger, the effect removing it, what the card says)}
REMOVALS = {
    "R": ("range_removal", 116, "si la cible subit un retrait de portée"),
    "APA": ("ap_removal", 1079, "si la cible subit une tentative de retrait de pa"),
    "MPA": ("mp_removal", 1080, "si la cible subit une tentative de retrait de pm"),
}
# A dodged attempt still counts as one; a removal that must land may not when the same spell repeats it
LANDS_ONCE = "range_removal"
TIMES_WORDS = re.compile(r"déclenchés (\d+) fois")
MARK_VERSIONS = frozenset(("dofus3", "beta"))
LONGEST_MARK = 10
DISPELS_A_SPELL = 406
STATE_GIVEN = re.compile(r"\bEON(\d+)\b")
STATE_TAKEN_OFF = re.compile(r"^EOFF(\d+)$")
TRAP = "trap"
PLACES_A_TRAP = 400
MOVES_ALONG_A_LINE = frozenset((5, 6, 783, 1021, 1022, 1043, 1103, 4001, 4002, 4003))
CASTER_STATE_ABSENT = re.compile(r"^\*e\d+$")
POINT = 80
NEED_FREE_CELL = 8
NO_SUCH_MONSTER = "F50000"
RIDDEN = {"DT": TRAP}
RIDER_HITS = 1
RAISES_BASE_DAMAGE, LOWERS_AP_COST = 293, 285
CASTER_STATE_HELD = re.compile(r"^\*E(\d+)$")
STACK_LABEL = "Stack %d"


def _cells(zone: Mapping[str, Any]) -> Set[Any]:
    """The cells a zone centred on (0, 0) covers, by the client's SpellZoneShape."""
    shape, size, inner = zone.get("shape"), zone.get("param1") or 0, zone.get("param2") or 0
    inside = {
        80: lambda line, square, axis, diagonal: line == 0,
        67: lambda line, square, axis, diagonal: inner <= line <= size,
        79: lambda line, square, axis, diagonal: line == size,
        88: lambda line, square, axis, diagonal: axis and inner <= line <= size,
        81: lambda line, square, axis, diagonal: axis and 1 <= line <= size,
        43: lambda line, square, axis, diagonal: diagonal and inner <= square <= size,
        35: lambda line, square, axis, diagonal: diagonal and 1 <= square <= size,
        71: lambda line, square, axis, diagonal: inner <= square <= size,
    }.get(shape)
    if inside is None:
        raise SystemExit("zone shape %s: its cells are not drawn, a trap's hit cannot be told" % shape)
    return {(x, y) for x in range(-size, size + 1) for y in range(-size, size + 1)
            if inside(abs(x) + abs(y), max(abs(x), abs(y)), x == 0 or y == 0, abs(x) == abs(y))}


def _covers(zone: Mapping[str, Any], trap_zone: Mapping[str, Any]) -> bool:
    return _cells(trap_zone) <= _cells(zone)


def _zone_of(situation: str) -> Optional[Dict[str, int]]:
    """The zone a row was read with, None in Dofus 2 whose files give none."""
    parts = situation.split("|")[1]
    if not parts:
        return None
    shape, size, inner = (int(part) for part in parts.split(","))
    return {"shape": shape, "param1": size, "param2": inner}


def trap_hits(spell: Mapping[str, Any], rows: Sequence[int]) -> List[int]:
    """Of the rows of the damage table waiting on the spell's trap, those landing on whoever sets it off: on its
    setting off, on enemies, in a zone that covers every cell of the trap."""
    blocks = [block for block in (spell.get("damage_templates") or {}).get("placed") or []
              if block.get("effect_id") == PLACES_A_TRAP and block.get("waits") == TRAP]
    placed = [(block, row) for block in blocks for row in block.get("normal") or []]
    if len(placed) != len(rows):
        raise SystemExit("spell %s: its trap rows no longer match the rows its trap places" % spell.get("ankama_id"))
    out = []
    for index, (block, row) in zip(sorted(rows), placed):
        laid = [effect.get("zone") or {} for level in spell["levels"] for effect in level.get("effects") or []
                if effect.get("effect_id") == PLACES_A_TRAP and _value(effect) == block.get("spell_id")]
        mask = str(row.get("situation") or "").split("|")[0].split(",")
        if not ("I" in str(row.get("triggers") or "").split("|") and "A" in mask and laid):
            continue
        reached = _zone_of(row["situation"])
        if reached and all(_covers(reached, zone) for zone in laid):
            out.append(index)
    return out


def _moves(level: Mapping[str, Any]) -> int:
    """1 when a cast on one enemy surely moves it along a line, else 0."""
    found = []
    for rows in (level, _critical(level)):
        found.append(int(any(effect.get("effect_id") in MOVES_ALONG_A_LINE and "A" in _mask(effect)
                             and all(token in ("a", "g", "A") or CASTER_STATE_ABSENT.match(token)
                                     for token in _mask(effect))
                             and not effect.get("random") and (effect.get("zone") or {}).get("shape") == POINT
                             for effect in _now(rows))))
    return min(found)


def _critical(level: Mapping[str, Any]) -> Mapping[str, Any]:
    return dict(level, effects=level.get("critical_effects") or level.get("effects"))


def _holds(effect: Mapping[str, Any], states: Set[int]) -> bool:
    return all((state in states) == held for held, state in _state_gates(effect))


def _triggered(level: Mapping[str, Any], states: Set[int], by_id, elements, critical: bool, hits: List[Any],
               given: Set[int]) -> None:
    """Runs the level on a target in these states, collecting the hits it takes and the states it is given."""
    before = set(states)
    for effect in _now(_critical(level) if critical else level):
        if not _holds(effect, before):
            continue
        dice = effect.get("dice") or {}
        if effect.get("effect_id") == GIVES_STATE:
            states.add(effect["value"])
            given.add(effect["value"])
        elif effect.get("effect_id") == REMOVES_STATE:
            states.discard(effect["value"])
        elif _run(effect, by_id) is not None:
            _triggered(_run(effect, by_id), states, by_id, elements, critical, hits, given)
        elif elements.get(effect.get("effect_element")):
            hits.append((elements[effect["effect_element"]], dice.get("min"), dice.get("max")))


def _mark(level: Mapping[str, Any], trigger: str, by_id, elements) -> Optional[Dict[str, Any]]:
    """{'normal', 'critical': the hit, 'hits': how many the mark lands} of one rank, None when it leaves no such mark."""
    placed = [(effect["dice"]["min"], arm) for effect in _now(level) if _mask(effect) == ["A"] and _run(effect, by_id)
              for arm in _run(effect, by_id).get("effects") or []
              if _mask(arm) == ["A"] and _run(arm, by_id)]
    arms = [arm for _child, arm in placed if arm.get("triggers") == trigger]
    ends = {int(state) for child, arm in placed for state in STATE_GIVEN.findall(str(arm.get("triggers") or ""))
            if any(row.get("effect_id") == DISPELS_A_SPELL and row.get("value") == child
                   for row in _now(_run(arm, by_id)))}
    if len(arms) != 1 or not ends:
        return None
    out: Dict[str, Any] = {}
    for critical in (False, True):
        states: Set[int] = set()
        given: Set[int] = set()
        landed = []
        while not given & ends and len(landed) < LONGEST_MARK:
            hits: List[Any] = []
            _triggered(_run(arms[0], by_id), states, by_id, elements, critical, hits, given)
            landed.append(hits)
        if any(hits != landed[0] or len(hits) != 1 for hits in landed):
            return None
        out["critical" if critical else "normal"] = landed[0][0]
        if out.setdefault("hits", len(landed)) != len(landed):
            return None
    return out


def _shown(level: Mapping[str, Any], mark: Mapping[str, Any], elements) -> bool:
    """Whether the card previews the mark's hit, the row the damage table keeps."""
    return all(hit in [(elements.get(effect.get("effect_element")), (effect.get("dice") or {}).get("min"),
                        (effect.get("dice") or {}).get("max"))
                       for effect in rows.get("effects") or [] if (effect.get("flags") or 0) & CLIENT_ONLY_FLAG]
               for hit, rows in ((mark["normal"], level), (mark["critical"], _critical(level))))


def _child(effect: Mapping[str, Any], by_id) -> Optional[Mapping[str, Any]]:
    """The spell level this row casts, whoever casts it, else None."""
    if effect.get("effect_id") not in CAST_EFFECT_IDS:
        return None
    grade = (effect.get("dice") or {}).get("max")
    return next((level for level in (by_id.get(_value(effect)) or {}).get("levels") or []
                 if level.get("grade") == grade), None)


def _reached(level: Mapping[str, Any], by_id, depth: int = 0) -> List[Mapping[str, Any]]:
    """The rows of the level and of every level its cast runs, whatever their trigger."""
    rows = [effect for effect in level.get("effects") or [] if not (effect.get("flags") or 0) & CLIENT_ONLY_FLAG]
    if depth > CHILD_DEPTH:
        return rows
    for effect in _now(level):
        child = _child(effect, by_id)
        if child is not None and child is not level:
            rows += _reached(child, by_id, depth + 1)
    return rows


def _card(level: Mapping[str, Any]) -> Set[Any]:
    """The hits the card previews: its client-only rows and those on a monster no fight holds."""
    return {(effect.get("effect_id"), (effect.get("dice") or {}).get("min"), (effect.get("dice") or {}).get("max"))
            for effect in level.get("effects") or []
            if (effect.get("flags") or 0) & CLIENT_ONLY_FLAG or NO_SUCH_MONSTER in _mask(effect)}


def _hits_run(child: Mapping[str, Any], by_id) -> Set[Any]:
    """The hits a level run on the target lands on it at once, through every level it runs."""
    return {(row.get("effect_id"), (row.get("dice") or {}).get("min"), (row.get("dice") or {}).get("max"))
            for row in _reached(child, by_id)
            if _mask(row) == ["A"] and row.get("effect_id") not in CAST_EFFECT_IDS
            and "I" in str(row.get("triggers") or "").split("|")
            and ((row.get("dice") or {}).get("min") or (row.get("dice") or {}).get("max"))}


def _state_mark(spell: Mapping[str, Any], by_id) -> Optional[int]:
    """The state a cast gives its target, whose going off runs the hit the card previews, else None."""
    found = set()
    for level in spell["levels"]:
        rows = _reached(level, by_id)
        given = {effect.get("value") for effect in rows
                 if effect.get("effect_id") == GIVES_STATE and "A" in _mask(effect)}
        card = _card(level)
        states = set()
        for effect in rows:
            taken_off = STATE_TAKEN_OFF.match(str(effect.get("triggers") or ""))
            child = _child(effect, by_id) if taken_off and "A" in _mask(effect) else None
            if child is None or int(taken_off.group(1)) not in given:
                continue
            hits = _hits_run(child, by_id)
            if hits and hits <= card:
                states.add(int(taken_off.group(1)))
        if len(states) != 1:
            return None
        found |= states
    return found.pop() if len(found) == 1 else None


def _rider(spell: Mapping[str, Any], by_id) -> Optional[str]:
    """The mark a cast's hit rides: one whose hit on the target runs the hit the card previews, else None."""
    found = set()
    for level in spell["levels"]:
        card = _card(level)
        riding = set()
        for effect in level.get("effects") or []:
            trigger = str(effect.get("triggers") or "")
            child = (_child(effect, by_id) if trigger in RIDDEN and _mask(effect) == ["A"]
                     and not (effect.get("flags") or 0) & CLIENT_ONLY_FLAG else None)
            hits = _hits_run(child, by_id) if child is not None else set()
            if hits and hits <= card:
                riding.add(RIDDEN[trigger])
        if len(riding) != 1:
            return None
        found |= riding
    return found.pop() if len(found) == 1 else None


def _removes(level: Mapping[str, Any], effect_id: int, value: Optional[int] = None) -> int:
    """How many times a cast on one enemy surely tries this removal, of this value when one is given."""
    found = []
    for rows in (level, _critical(level)):
        found.append(sum(1 for effect in _now(rows) if effect.get("effect_id") == effect_id
                         and (value is None or effect.get("value") == value)
                         and "A" in _mask(effect) and set(_mask(effect)) <= {"a", "g", "A"}
                         and not effect.get("random") and not (effect.get("zone") or {}).get("param2")))
    return min(found)


def _run_on_the_caster(level: Mapping[str, Any], by_id, held=(), depth: int = 0) -> List[Any]:
    """[(spell, the caster states its row asks the caster to hold)] of each spell the level runs on its caster at once, through every level they run."""
    out = []
    for effect in _now(level):
        mask = _mask(effect)
        child = _child(effect, by_id)
        states = [CASTER_STATE_HELD.match(token) for token in mask[1:]]
        if child is None or mask[:1] != ["C"] or not all(states) or depth > CHILD_DEPTH:
            continue
        gates = tuple(held) + tuple(int(found.group(1)) for found in states)
        out.append((_value(effect), gates))
        out += _run_on_the_caster(child, by_id, gates, depth + 1)
    return out


def _stacking(counter: Mapping[str, Any], reader: int) -> Optional[Any]:
    """(effect, value, most stacks) of the rows a spell leaves on its caster changing the reader's base damage or AP cost, else None."""
    rows = [effect for level in counter.get("levels") or [] for effect in level.get("effects") or []
            if effect.get("effect_id") in (RAISES_BASE_DAMAGE, LOWERS_AP_COST) and _mask(effect)[:1] == ["C"]
            and (effect.get("dice") or {}).get("min") == reader and effect.get("duration")
            and not effect.get("delay") and "I" in str(effect.get("triggers") or "").split("|")]
    if not rows:
        return None
    kinds = {(effect["effect_id"], effect.get("value")) for effect in rows}
    caps = {level.get("max_stack") for level in counter["levels"]}
    cap = next(iter(caps))
    if len(kinds) != 1 or len(caps) != 1 or not isinstance(cap, int) or cap < 1:
        raise SystemExit("spell %s: the stacks it leaves on spell %s are not read" % (counter.get("ankama_id"), reader))
    (effect_id, value), = kinds
    return effect_id, int(value), cap


def _resets(spell: Mapping[str, Any], counter: int) -> bool:
    """Whether a cast of every rank takes the counter spell's stacks off its caster."""
    return bool(spell.get("levels")) and all(
        any(effect.get("effect_id") == DISPELS_A_SPELL and effect.get("value") == counter and _mask(effect) == ["C"]
            for effect in _now(level)) for level in spell["levels"])


def _givers(all_spells: Sequence[Mapping[str, Any]]) -> Dict[int, Set[str]]:
    """{caster state: the names of the spells giving it to their caster}."""
    out: Dict[int, Set[str]] = {}
    for spell in all_spells:
        for level in spell.get("levels") or []:
            for effect in level.get("effects") or []:
                if effect.get("effect_id") == GIVES_STATE and _mask(effect) == ["C"]:
                    out.setdefault(effect.get("value"), set()).add(spell.get("name_en"))
    return out


def _read_counter(reader: Mapping[str, Any], counter: int, kind: Any, stacks: Mapping[int, List[List[int]]]
                  ) -> Dict[str, Any]:
    """The counter the reader reads: its Stack groups for the base damage, a lower AP cost for each stack, taken off by its cast."""
    effect_id, value, cap = kind
    reader_id = reader["ankama_id"]
    out: Dict[str, Any] = {"id": counter, "start": 0, "fed": True}
    if effect_id == RAISES_BASE_DAMAGE:
        groups = stacks.get(reader_id) or []
        own = {(effect.get("value"), level.get("max_stack")) for level in reader["levels"]
               for effect in level.get("effects") or []
               if effect.get("effect_id") == RAISES_BASE_DAMAGE and (effect.get("dice") or {}).get("min") == reader_id}
        if len(groups) != cap + 1 or own != {(value, cap)}:
            raise SystemExit("spell %s: its Stack groups no longer match the %d stacks of %+d base damage spell %s "
                             "leaves" % (reader_id, cap, value, counter))
        out["faces"] = ([((("<", 1),), groups[0])] + [((("=", stack),), groups[stack]) for stack in range(1, cap)]
                        + [(((">", cap - 1),), groups[cap])])
    else:
        out["ap"] = [(((">", stack),), -value) for stack in range(cap)]
    out["moves"] = [[(-stack, (("=", stack),)) for stack in range(1, cap + 1)] for _level in reader["levels"]]
    return out


def _trap_counters(marks: Dict[int, Dict[str, Any]], known: Set[Any], by_id, stacks, givers
                   ) -> Dict[int, Dict[str, Any]]:
    """{spell: the counter it reads}, the stacks a trap's hit leaves on its caster that a known spell reads and takes off when cast; each placed mark gets the step its hit makes on them."""
    read_on: Dict[int, Dict[str, Any]] = {}
    for spell_id, mark in marks.items():
        if not mark.get("placed"):
            continue
        children = [(_value(effect), (effect.get("dice") or {}).get("max"))
                    for level in by_id[spell_id]["levels"] for effect in _now(level)
                    if effect.get("effect_id") == PLACES_A_TRAP]
        reached = {}
        for child, grade in children:
            level = next((level for level in (by_id.get(child) or {}).get("levels") or []
                          if level.get("grade") == grade), None)
            for counter, gates in _run_on_the_caster(level or {}, by_id):
                reached.setdefault(counter, set()).add(gates)
        steps = {}
        for counter, gates in sorted(reached.items()):
            if len(gates) != 1:
                raise SystemExit("spell %s: its trap runs spell %s in several caster states" % (spell_id, counter))
            readers = [(reader, kind) for reader in sorted(known) if reader in by_id and _resets(by_id[reader], counter)
                       for kind in [_stacking(by_id[counter], reader)] if kind]
            if not readers:
                continue
            if len(readers) > 1:
                raise SystemExit("spell %s: spells %s read its stacks" % (counter, [found for found, _kind in readers]))
            (reader, kind), = readers
            name = by_id[reader].get("name_en")
            unexplained = [state for state in next(iter(gates)) if name not in givers.get(state, ())]
            if unexplained:
                raise SystemExit("spell %s: its trap runs spell %s in caster states %s no spell named %s gives"
                                 % (spell_id, counter, unexplained, name))
            read_on[reader] = _read_counter(by_id[reader], counter, kind, stacks)
            steps[counter] = [(1, (("<", kind[2]),))]
        if steps:
            mark["steps"] = steps
    return read_on


def read(books: Mapping[str, Set[Any]], all_spells: Sequence[Mapping[str, Any]], game_version: str,
         known_by_class: Mapping[str, Set[Any]], waiting: Mapping[int, Mapping[int, str]],
         elements: Mapping[int, str], casting, placed: Optional[Mapping[int, List[int]]] = None,
         stacks: Optional[Mapping[int, List[List[int]]]] = None) -> Dict[str, Dict[str, Any]]:
    """{class: {'marks': {spell: what it leaves, or the mark its hit rides}, 'removes': {row trigger: {spell: removals per rank}}, 'casts': entries of the spells that only remove, 'counters': {spell: the counter a trap's hit raises and its cast reads}}}; waiting is CONDITIONAL_ROWS, placed {trap spell: the rows of its hit}, stacks {spell: the rows of each of its Stack groups}."""
    if game_version not in MARK_VERSIONS:
        return {}
    by_id = {spell.get("ankama_id"): spell for spell in all_spells}
    givers = None
    out: Dict[str, Dict[str, Any]] = {}
    for class_name, book in books.items():
        marks, removes = {}, {}
        for spell_id in sorted(book & set(waiting)):
            for row, name in waiting[spell_id].items():
                client, effect_id, quote = next(((code,) + found[1:] for code, found in REMOVALS.items()
                                                 if found[0] == name), (None, None, None))
                if client is None:
                    continue
                spell = by_id[spell_id]
                card = str(spell.get("description_fr") or "").lower()
                times = TIMES_WORDS.search(card)
                read_at = [_mark(level, client, by_id, elements) for level in spell["levels"]]
                if (quote not in card or not times
                        or any(mark is None or mark["hits"] != int(times.group(1)) or not _shown(level, mark, elements)
                               for level, mark in zip(spell["levels"], read_at))):
                    raise SystemExit("spell %s: its mark no longer lands what its card says" % spell_id)
                marks[spell_id] = {"trigger": name, "row": row, "hits": int(times.group(1))}
                if name == LANDS_ONCE:
                    marks[spell_id]["once"] = True
                removes[name] = {other: counts for other in sorted(book) if other in by_id
                                 for counts in [[_removes(level, effect_id) for level in by_id[other]["levels"]]]
                                 if any(counts)}
        for spell_id in sorted(book & set(waiting) - set(marks)):
            labels = set(waiting[spell_id].values())
            state = _state_mark(by_id[spell_id], by_id) if spell_id in by_id and len(labels) == 1 else None
            if state is None:
                continue
            name = labels.pop()
            removing = {other: counts for other in sorted(book - {spell_id}) if other in by_id
                        for counts in [[_removes(level, REMOVES_STATE, state) for level in by_id[other]["levels"]]]
                        if any(counts)}
            if not removing:
                continue
            if name in removes:
                raise SystemExit("spell %s: its mark waits on %s like another mark of its class" % (spell_id, name))
            marks[spell_id] = {"trigger": name, "rows": sorted(waiting[spell_id]), "hits": 1}
            removes[name] = removing
        traps = sorted(book & set(placed or {}) - set(marks))
        for spell_id in traps:
            if not all((level.get("flags") or 0) & NEED_FREE_CELL for level in by_id[spell_id]["levels"]):
                raise SystemExit("spell %s: its trap can be laid under its target, decide how it lands" % spell_id)
        moving = {other: counts for other in sorted(book) if traps and other in by_id
                  for counts in [[_moves(level) for level in by_id[other]["levels"]]] if any(counts)}
        if moving:
            if TRAP in removes:
                raise SystemExit("class %s: its traps wait on %s like another mark of its class" % (class_name, TRAP))
            for spell_id in traps:
                marks[spell_id] = {"trigger": TRAP, "rows": placed[spell_id], "hits": 1, "placed": True}
            removes[TRAP] = moving
        laid = {mark["trigger"] for mark in marks.values() if mark.get("placed")}
        for spell_id in sorted(book & set(waiting) - set(marks)) if laid else ():
            labels = set(waiting[spell_id].values())
            rides = _rider(by_id[spell_id], by_id) if spell_id in by_id and len(labels) == 1 else None
            if rides in laid:
                marks[spell_id] = {"trigger": labels.pop(), "rows": sorted(waiting[spell_id]), "hits": RIDER_HITS,
                                   "rides": rides}
        read_on = {}
        if laid:
            if givers is None:
                givers = _givers(all_spells)
            read_on = _trap_counters(marks, book & known_by_class[class_name], by_id, stacks or {}, givers)
        if marks:
            known = known_by_class[class_name]
            removing = sorted(set().union(*removes.values()) - known)
            out[class_name] = {"marks": marks, "removes": removes,
                               "casts": [_cast_entry(by_id[spell_id], casting) for spell_id in removing]}
            if read_on:
                out[class_name]["counters"] = read_on
    return out
