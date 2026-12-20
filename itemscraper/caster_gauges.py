# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What a class reads on its own caster through a turn, from the client's rows: the Sacrier's Suffering and the Ouginak's Rage."""
from __future__ import annotations

import re
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple

LIFE, RAGE = "life", "rage"
# {class: (what is read, the spell setting its levels)}
GAUGES_BY_VERSION: Dict[str, Dict[str, Tuple[str, int]]] = {
    version: {"Sacrier": (LIFE, 14087), "Ouginak": (RAGE, 13745)} for version in ("dofus3", "beta")}
# (the card of the beast form, what it says of the weapon)
NO_WEAPON_CARD = (23988, "et de son arme")

FINAL_DAMAGE, SPELL_DAMAGE, LOSES_LIFE = 1171, 2812, 1048
GIVES_STATE, REMOVES_STATE, LONGEST_RANGE = 950, 951, 2905
RUNS_A_SPELL = frozenset((792, 1160))
CLIENT_ONLY_FLAG = 16
CHILD_DEPTH = 3
LIFE_GATE = re.compile(r"^([vV])(\d+)$")
STATE_GATE = re.compile(r"^\*?([eE])(\d+)$")
STATE_TEST = re.compile(r"^HS([=!])(\d+)$")


def _value(effect: Mapping[str, Any]) -> int:
    return int((effect.get("dice") or {}).get("min") or 0)


def _now(level: Optional[Mapping[str, Any]]) -> List[Mapping[str, Any]]:
    """The rows a cast of this level lands at once."""
    return [effect for effect in (level or {}).get("effects") or []
            if "I" in str(effect.get("triggers") or "").split("|") and not effect.get("delay")
            and not (effect.get("flags") or 0) & CLIENT_ONLY_FLAG]


def _mask(effect: Mapping[str, Any]) -> List[str]:
    return [token for token in str(effect.get("target_mask") or "").split(",") if token]


def _on_the_caster(effect: Mapping[str, Any]) -> bool:
    return _mask(effect)[:1] == ["C"]


def _state_gates(effect: Mapping[str, Any]) -> List[Tuple[bool, int]]:
    """[(held or not, state)] the row's mask asks of its target."""
    return [(found.group(1) == "E", int(found.group(2)))
            for found in map(STATE_GATE.match, _mask(effect)) if found]


def _run(effect: Mapping[str, Any], by_id: Mapping[Any, Mapping[str, Any]]) -> Optional[Mapping[str, Any]]:
    """The spell level this row runs, else None."""
    if effect.get("effect_id") not in RUNS_A_SPELL:
        return None
    grade = (effect.get("dice") or {}).get("max")
    return next((level for level in (by_id.get(_value(effect)) or {}).get("levels") or []
                 if level.get("grade") == grade), None)


def _final_damage(level: Optional[Mapping[str, Any]]) -> int:
    return sum(_value(effect) for effect in _now(level)
               if effect.get("effect_id") == FINAL_DAMAGE and _on_the_caster(effect))


def _suffering(spell: Mapping[str, Any], by_id) -> List[Tuple[int, int]]:
    """[(least % of life, % final damage)], highest life first."""
    steps = []
    for effect in _now(spell["levels"][0]):
        gates = dict(found.groups() for found in map(LIFE_GATE.match, _mask(effect)) if found)
        child = _run(effect, by_id)
        if child is None or not gates:
            raise SystemExit("spell %s: a row of its life levels is not read" % spell["ankama_id"])
        steps.append((int(gates.get("v", 0)), int(gates.get("V", 101)), _final_damage(child)))
    steps.sort(reverse=True)
    if (not steps or [under for _least, under, _final in steps]
            != [101] + [least for least, _under, _final in steps[:-1]] or steps[-1][0]):
        raise SystemExit("spell %s: its life levels leave a gap" % spell["ankama_id"])
    return [(least, final) for least, _under, final in steps]


def _rage(spell: Mapping[str, Any], by_id) -> Tuple[List[FrozenSet[int]], List[int], Dict[int, List[int]], Dict[int, int]]:
    """(states of each Rage value, its % final damage, {grade: value after one from each value}, {spell: longest range in the last one})."""
    grades = {level["grade"]: level for level in spell["levels"]}

    def after(states, level):
        kept, final, ranges = set(states), 0, {}
        for effect in _now(level):
            if not _on_the_caster(effect) or any((state in states) != held
                                                 for held, state in _state_gates(effect)):
                continue
            if effect.get("effect_id") == GIVES_STATE:
                kept.add(effect["value"])
            elif effect.get("effect_id") == REMOVES_STATE:
                kept.discard(effect["value"])
            elif _run(effect, by_id) is not None:
                for row in _now(_run(effect, by_id)):
                    if row.get("effect_id") == GIVES_STATE and _on_the_caster(row):
                        kept.add(row["value"])
                    elif row.get("effect_id") == LONGEST_RANGE:
                        ranges[_value(row)] = row["value"]
                final += _final_damage(_run(effect, by_id))
        return frozenset(kept), final, ranges

    values, finals, ranges = [frozenset()], [0], {}
    while True:
        found, final, capped = after(values[-1], grades[1])
        if found == values[-1]:
            break
        if found in values:
            raise SystemExit("spell %s: its values loop" % spell["ankama_id"])
        values.append(found)
        finals.append(final)
        ranges = capped
    if any(finals[:-1]) or not finals[-1]:
        raise SystemExit("spell %s: final damage comes before its last value" % spell["ankama_id"])
    steps = {}
    for grade, level in grades.items():
        reached = [after(states, level)[0] for states in values]
        if not set(reached) <= set(values):
            raise SystemExit("spell %s: grade %s leaves its values" % (spell["ankama_id"], grade))
        steps[grade] = [values.index(states) for states in reached]
    return values, finals, steps, ranges


def _lost_by(level: Optional[Mapping[str, Any]], by_id, depth=0) -> int:
    """% of life the rows of this level and of the spells it runs take, on a caster in no state."""
    lost = 0
    for effect in _now(level):
        if not _on_the_caster(effect) or any(held for held, _state in _state_gates(effect)):
            continue
        if effect.get("effect_id") == LOSES_LIFE:
            lost += _value(effect)
        elif depth < CHILD_DEPTH:
            lost += _lost_by(_run(effect, by_id), by_id, depth + 1)
    return lost


def _rage_moved(spell: Mapping[str, Any], gauge_id: int, by_id) -> List[int]:
    """The grade of the Rage spell a cast of each rank surely runs, 0 for none: at once, or through a child reading a mark the cast puts."""
    out = []
    for level in spell.get("levels") or []:
        grades, marks = [], set()
        for effect in _now(level):
            child = _run(effect, by_id)
            if child is None:
                continue
            if _value(effect) == gauge_id:
                if _mask(effect) == ["C"]:
                    grades.append(effect["dice"]["max"])
                continue
            marks.update(row["value"] for row in _now(child) if row.get("effect_id") == GIVES_STATE)
            if not _on_the_caster(effect):
                continue
            grades += [row["dice"]["max"] for row in _now(child)
                       if _run(row, by_id) is not None and _value(row) == gauge_id and _on_the_caster(row)
                       and all(held and state in marks for held, state in _state_gates(row))]
        if len(grades) > 1:
            raise SystemExit("spell %s moves Rage more than once a cast" % spell["ankama_id"])
        out.append(grades[0] if grades else 0)
    return out


def _barred(spell: Mapping[str, Any], values: Sequence[FrozenSet[int]]) -> List[List[int]]:
    """The values each rank cannot be cast at, any other state taken as off."""
    out = []
    for level in spell.get("levels") or []:
        wanted = level.get("states_criterion") or ""
        choices = [[STATE_TEST.match(test) for test in choice.split("&")]
                   for choice in wanted.split("|")] if wanted else [[]]
        if any(test is None for choice in choices for test in choice):
            raise SystemExit("spell %s: the condition %r is not read" % (spell["ankama_id"], wanted))
        out.append([value for value, states in enumerate(values)
                    if not any(all((int(test.group(2)) in states) == (test.group(1) == "=")
                                   for test in choice) for choice in choices)])
    return out


def _values_without_weapon(values: Sequence[FrozenSet[int]], by_id) -> List[int]:
    card_id, quote = NO_WEAPON_CARD
    card = by_id.get(card_id) or {}
    if quote not in str(card.get("description_fr") or ""):
        raise SystemExit("spell %s no longer says %r; the beast form was read on that sentence"
                         % (card_id, quote))
    given = {row["value"] for level in card["levels"] for row in _now(level)
             if row.get("effect_id") == GIVES_STATE}
    return [value for value, states in enumerate(values) if states & given]


def _cast_entry(spell: Mapping[str, Any], casting) -> Dict[str, Any]:
    """A spell outside DAMAGE_SPELLS, with the % spell damage it gives its caster."""
    entry = {"spell_id": spell["ankama_id"], "name": spell["name_en"],
             "levels": [int(level) for level in spell["level_requirements"]],
             "casting": casting(spell, len(spell["level_requirements"]))}
    raised = [sum(_value(effect) for effect in _now(level)
                  if effect.get("effect_id") == SPELL_DAMAGE and _on_the_caster(effect))
              for level in spell["levels"]]
    if any(raised):
        entry["perspedam"] = raised
    return entry


def read(books: Mapping[str, Set[Any]], all_spells: Sequence[Mapping[str, Any]], game_version: str,
         known_by_class: Mapping[str, Set[Any]], casting) -> Dict[str, Dict[str, Any]]:
    """{class: its gauge}, known_by_class being the spells another table lets the turn cast."""
    by_id = {spell.get("ankama_id"): spell for spell in all_spells}
    out: Dict[str, Dict[str, Any]] = {}
    for class_name, (kind, gauge_id) in GAUGES_BY_VERSION.get(game_version, {}).items():
        book = sorted(books[class_name])
        missing = [spell_id for spell_id in [gauge_id] + book if spell_id not in by_id]
        if missing:
            raise SystemExit("%s: spells %s are missing" % (class_name, missing))
        known = known_by_class[class_name]
        if kind == LIFE:
            costs = {spell_id: lost for spell_id in book
                     for lost in [[_lost_by(level, by_id) for level in by_id[spell_id]["levels"]]]
                     if any(lost)}
            table = {"reads": kind, "final": _suffering(by_id[gauge_id], by_id), "loses": costs}
            moving = set(costs)
        else:
            values, finals, steps, ranges = _rage(by_id[gauge_id], by_id)
            moved = {spell_id: grades for spell_id in book
                     for grades in [_rage_moved(by_id[spell_id], gauge_id, by_id)] if any(grades)}
            raising = {grade for grade, after in steps.items()
                       if any(value > place for place, value in enumerate(after))}
            moving = {spell_id for spell_id, grades in moved.items() if set(grades) <= raising}
            cast = [spell_id for spell_id in book if spell_id in known | moving]
            bars = {spell_id: barred for spell_id in cast
                    for barred in [_barred(by_id[spell_id], values)] if any(barred)}
            table = {"reads": kind,
                     "final": [(value, final) for value, final in reversed(list(enumerate(finals)))
                               if final or not value],
                     "states": [sorted(states) for states in values], "steps": steps,
                     "moves": {spell_id: moved[spell_id] for spell_id in cast if spell_id in moved},
                     "bars": bars, "weapon_bars": _values_without_weapon(values, by_id),
                     "ranges": {spell_id: ranges[spell_id] for spell_id in cast if spell_id in ranges}}
        table["casts"] = [_cast_entry(by_id[spell_id], casting) for spell_id in book
                          if spell_id in moving - known]
        out[class_name] = table
    return out
