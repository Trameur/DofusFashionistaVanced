# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The marks a class leaves on its target, each landing a hit when an AP, MP or range removal follows, and the spells that remove some, from the client's rows."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

try:
    from .caster_gauges import (CLIENT_ONLY_FLAG, GIVES_STATE, REMOVES_STATE, _cast_entry, _mask, _now, _run,
                                _state_gates)
except ImportError:
    from caster_gauges import (CLIENT_ONLY_FLAG, GIVES_STATE, REMOVES_STATE, _cast_entry, _mask, _now, _run,
                               _state_gates)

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


def _removes(level: Mapping[str, Any], effect_id: int) -> int:
    """How many times a cast on one enemy surely tries this removal."""
    found = []
    for rows in (level, _critical(level)):
        found.append(sum(1 for effect in _now(rows) if effect.get("effect_id") == effect_id
                         and "A" in _mask(effect) and set(_mask(effect)) <= {"a", "g", "A"}
                         and not effect.get("random") and not (effect.get("zone") or {}).get("param2")))
    return min(found)


def read(books: Mapping[str, Set[Any]], all_spells: Sequence[Mapping[str, Any]], game_version: str,
         known_by_class: Mapping[str, Set[Any]], waiting: Mapping[int, Mapping[int, str]],
         elements: Mapping[int, str], casting) -> Dict[str, Dict[str, Any]]:
    """{class: {'marks': {spell: what it leaves}, 'removes': {row trigger: {spell: removals per rank}}, 'casts': entries of the spells that only remove}}; waiting is CONDITIONAL_ROWS."""
    if game_version not in MARK_VERSIONS:
        return {}
    by_id = {spell.get("ankama_id"): spell for spell in all_spells}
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
        if marks:
            known = known_by_class[class_name]
            removing = sorted(set().union(*removes.values()) - known)
            out[class_name] = {"marks": marks, "removes": removes,
                               "casts": [_cast_entry(by_id[spell_id], casting) for spell_id in removing]}
    return out
