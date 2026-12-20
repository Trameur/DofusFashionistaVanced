# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The elemental states a class's casts put on their target, what two of them combine into and the casts reading them, from the client's rows: the Huppermage."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

try:
    from .caster_gauges import (CLIENT_ONLY_FLAG, GIVES_STATE, REMOVES_STATE, STATE_GATE, _mask, _now,
                                _on_the_caster, _run, _value)
except ImportError:
    from caster_gauges import (CLIENT_ONLY_FLAG, GIVES_STATE, REMOVES_STATE, STATE_GATE, _mask, _now,
                               _on_the_caster, _run, _value)

# {class: the spell combining the states on a target}
COMBINERS_BY_VERSION: Dict[str, Dict[str, int]] = {version: {"Huppermage": 13671} for version in ("dofus3", "beta")}

POWER, DAMAGE_TAKEN, RAISES_A_SPELL, DISPELS_A_SPELL = 138, 1163, 293, 406
STOLEN_STATS = {271: "str", 269: "int", 266: "cha", 268: "agi"}
LANGUAGES = ("en", "fr", "es", "pt", "de")
UNKNOWN = "unknown"
CHILD_DEPTH = 6


class _NotTold(Exception):
    """A row hangs on something other than the states of the target."""


def _gates(effect: Mapping[str, Any]) -> List[Tuple[bool, bool, int]]:
    """[(read on the caster, held or not, state)] of the row's mask."""
    return [(token.startswith("*"), found.group(1) == "E", int(found.group(2)))
            for token in _mask(effect) for found in [STATE_GATE.match(token)] if found]


def _on_the_target(effect: Mapping[str, Any]) -> bool:
    return "A" in _mask(effect)


class _States:
    """The states of a class, read from the spell that combines them."""

    def __init__(self, combiner: int, by_id, class_name: str) -> None:
        self.by_id = by_id
        self.combiner = combiner
        self.class_name = class_name
        self.pairs: Dict[frozenset, int] = {}
        for effect in _now(by_id[combiner]["levels"][0]):
            pair = frozenset(state for _own, held, state in _gates(effect) if held)
            if _run(effect, by_id) is None or not _on_the_target(effect) or len(pair) != 2 or pair in self.pairs:
                self.fails(combiner, "a combination is not read")
            self.pairs[pair] = _value(effect)
        self.states = sorted(frozenset().union(*self.pairs))
        if len(self.pairs) != len(self.states) * (len(self.states) - 1) // 2:
            self.fails(combiner, "two of its states combine into nothing")
        self.order = sorted(self.pairs.values())
        self.raises: Dict[int, Dict[str, int]] = {}
        self.combinations = [self._combination(number) for number in self.order]

    @staticmethod
    def fails(number: int, why: str) -> None:
        raise SystemExit("spell %s: %s" % (number, why))

    def _combination(self, number: int) -> Dict[str, Any]:
        """What a combination gives its caster and leaves on its target; it takes every state off first."""
        spell = self.by_id[number]
        level = spell["levels"][0]
        rows = _now(level)
        first = _run(rows[0], self.by_id) if rows else None
        taken = {row["value"] for row in _now(first) if row.get("effect_id") == REMOVES_STATE and _on_the_target(row)}
        if not set(self.states) <= taken or level.get("max_stack") != 1:
            self.fails(number, "it no longer takes every state off its target, or stacks")
        power = [_value(row) for row in rows if row.get("effect_id") == POWER and _mask(row) == ["C"]]
        hurt = [_value(row) for row in level["effects"] if row.get("effect_id") == DAMAGE_TAKEN
                and row.get("triggers") == "D" and _mask(row) == ["A"]
                and not (row.get("flags") or 0) & CLIENT_ONLY_FLAG]
        if len(power) != 1 or len(hurt) > 1:
            self.fails(number, "its Power or damage taken is not read")
        self._read_raises(number, rows)
        pair = next(pair for pair, found in self.pairs.items() if found == number)
        return {"spell_id": number, "states": sorted(pair), "power": power[0], "taken": hurt[0] if hurt else 100,
                "name": {language: re.sub(r"\s*<sprite[^>]*>", "", spell["name_%s" % language])
                         for language in LANGUAGES}}

    def _read_raises(self, number: int, rows) -> None:
        """The base damage each combination adds to a spell, through the state its caster starts with."""
        found: Dict[int, Dict[str, int]] = {}

        def walk(level, depth):
            for row in _now(level):
                if row.get("effect_id") == RAISES_A_SPELL and _on_the_caster(row):
                    found[_value(row)] = {"damage": row["value"], "most": level.get("max_stack") or 0}
                elif depth and _run(row, self.by_id) is not None and _on_the_caster(row):
                    walk(_run(row, self.by_id), depth - 1)

        for row in rows:
            run = _run(row, self.by_id)
            if run is not None and _on_the_caster(row) and all(
                    own and held and self._starts_with(state) for own, held, state in _gates(row)):
                walk(run, 2)
        if number == self.order[0]:
            self.raises = found
        elif found != self.raises:
            self.fails(number, "it does not raise the spells the others raise")

    def _starts_with(self, state: int) -> bool:
        """Whether a spell the class starts every fight with puts this state on its caster for good."""
        return any(row.get("effect_id") == GIVES_STATE and row["value"] == state and row.get("duration") == -1
                   for spell in self.by_id.values()
                   if spell.get("type_name_en") == "%s Starting Spells" % self.class_name
                   for level in spell.get("levels") or [] for row in _now(level) if _on_the_caster(row))

    def cast(self, level: Mapping[str, Any], key: str, start: Optional[int]) -> Tuple[Optional[int], List[int]]:
        """(the state left, the combinations made) by one cast on a target in this state."""
        standing = {start} - {None}
        made: List[int] = []

        def moves(level, depth=CHILD_DEPTH) -> bool:
            return any(row.get("effect_id") in (GIVES_STATE, REMOVES_STATE) and row["value"] in self.states
                       and _on_the_target(row) or depth and moves(_run(row, self.by_id), depth - 1) for row in _now(level))

        def run(rows, depth):
            before = frozenset(standing)
            for row in rows:
                child = _run(row, self.by_id)
                aimed = _on_the_target(row)
                if aimed and any((state in before) != held for own, held, state in _gates(row)
                                 if not own and state in self.states) or child is None and not aimed:
                    continue
                state = row["value"] if row.get("effect_id") in (GIVES_STATE, REMOVES_STATE) else None
                if state not in self.states and (child is None or not moves(child)):
                    continue
                if any(own or not aimed or state not in self.states for own, _held, state in _gates(row)):
                    raise _NotTold()
                if child is not None:
                    if _value(row) in self.order:
                        made.append(_value(row))
                    if not depth:
                        raise _NotTold()
                    run(_now(child), depth - 1)
                elif row["effect_id"] == GIVES_STATE:
                    standing.add(state)
                else:
                    standing.discard(state)

        run(_now({"effects": level.get(key) or level.get("effects")}), CHILD_DEPTH)
        if len(standing) > 1:
            raise _NotTold()
        return next(iter(standing), None), made

    def moved(self, number: int, level: Mapping[str, Any], places, steps) -> Optional[List[Any]]:
        """[[place left, combinations made] or None where nothing tells what the cast does] from no state then from each, None for a cast leaving them alone; -1 is a state nothing tells."""
        out = []
        for start in [None] + self.states:
            place = places.index([] if start is None else ["target %d" % start])
            after = places[steps[place][1]] if steps else places[place]
            if UNKNOWN in after:
                out.append([-1, []])
                continue
            try:
                left, made = self.cast(level, "effects", start)
                if self.cast(level, "critical_effects", start) != (left, made):
                    raise _NotTold()
            except _NotTold:
                out.append(None)
                continue
            if ([] if left is None else [left]) != [state for state in self.states if "target %d" % state in after]:
                self.fails(number, "its cast leaves other states than those its AP are read in")
            out.append([0 if left is None else self.states.index(left) + 1, [self.order.index(one) for one in made]])
        return None if out == [[place, []] for place in range(len(out))] else out

    def read_by(self, number: int, level: Mapping[str, Any], elements: Mapping[Any, str]) -> Optional[Dict[str, Any]]:
        """{'hits': [element landed in each state], 'steals': [[stat, amount] taken before that hit]} of a cast whose hits all ask for a state, else None."""
        hits: Dict[int, str] = {}
        steals: Dict[int, List[Any]] = {}
        for key in ("effects", "critical_effects"):
            for row in _now({"effects": level.get(key)}):
                wanted = [state for own, held, state in _gates(row) if held and not own and state in self.states]
                stolen, element = STOLEN_STATS.get(row.get("effect_id")), elements.get(row.get("effect_element"))
                if not _on_the_target(row) or stolen is None and element is None:
                    continue
                if not wanted:
                    return None
                if len(wanted) != 1:
                    self.fails(number, "a row asks for several states")
                if stolen is None:
                    if hits.setdefault(wanted[0], element) != element:
                        self.fails(number, "a state lands two elements")
                elif (wanted[0] in hits and wanted[0] not in steals) or (row.get("duration") or 0) < 1 \
                        or steals.setdefault(wanted[0], [stolen, _value(row)]) != [stolen, _value(row)]:
                    self.fails(number, "its steal is not read")
        if not hits:
            return None
        if sorted(hits) != self.states or steals and sorted(steals) != self.states:
            self.fails(number, "a state lands nothing")
        out: Dict[str, Any] = {"hits": [hits[state] for state in self.states]}
        if steals:
            out["steals"] = [steals[state] for state in self.states]
        return out


def read(books: Mapping[str, Set[Any]], all_spells: Sequence[Mapping[str, Any]], game_version: str,
         known_by_class: Mapping[str, Set[Any]], ap_back: Mapping[str, Any],
         elements: Mapping[Any, str]) -> Dict[str, Dict[str, Any]]:
    """{class: its elemental states}: 'states', 'combinations', 'moves' {spell: per rank, what its cast does from no state then from each}, 'reads' {spell: per rank, what it lands in each}, 'raises' {spell: base damage each combination adds to it}."""
    by_id = {spell.get("ankama_id"): spell for spell in all_spells}
    out: Dict[str, Dict[str, Any]] = {}
    for class_name, combiner in COMBINERS_BY_VERSION.get(game_version, {}).items():
        found = _States(combiner, by_id, class_name)
        table = ap_back[class_name]
        steps_of = {entry["spell_id"]: [table["steps"][step] for step in entry["steps"]] for entry in table["spells"]}
        moves: Dict[int, List[Any]] = {}
        reads: Dict[int, List[Any]] = {}
        for number in sorted(spell_id for spell_id in books[class_name]
                             if spell_id in known_by_class[class_name] | set(steps_of) and spell_id in by_id):
            levels = by_id[number]["levels"]
            ranks = steps_of.get(number) or [None] * len(levels)
            moved = [found.moved(number, level, table["states"], steps) for level, steps in zip(levels, ranks)]
            if any(moved):
                moves[number] = moved
            landed = [found.read_by(number, level, elements) for level in levels]
            if any(landed):
                if not all(landed):
                    found.fails(number, "some of its ranks land without a state")
                reads[number] = landed
        raises = {number: entry for number, entry in found.raises.items() if number in known_by_class[class_name]}
        for number in raises:
            if not any(row.get("effect_id") == DISPELS_A_SPELL and _on_the_caster(row)
                       for level in by_id[number]["levels"] for row in _now(level)):
                found.fails(number, "its raise no longer ends with its cast")
        out[class_name] = {"states": found.states, "combinations": found.combinations, "moves": moves,
                           "reads": reads, "raises": raises}
    return out
