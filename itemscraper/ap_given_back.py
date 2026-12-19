# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The AP class spells surely give back to their caster at once, read from the client's rows, and the AP no row makes sure."""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

try:
    from . import generate_defense_spells as gd
except ImportError:
    import generate_defense_spells as gd

#: Sets of states a class's casts can leave; more means a table no turn can carry
MOST_STATES = 200
# Why AP a spell can give is not counted
CHANCE, CONDITION, STATE, OWN_AIM, TRIGGER = "chance", "condition", "state", "cast on the caster", "trigger"
TAKEN_BACK = "taken back by the cast"
BARE = "without its buffs"
# What one effect sets off: every rune, glyph or bomb these effects place
SETS_OFF = {2023: (2022,), 1026: (401, 402, 1091, 1165), 1009: (gd.gds.BOMB_EFFECT_ID,)}
# A state a draw, an event or an unread test may have moved
UNKNOWN = "unknown"

Held = Tuple[FrozenSet[int], FrozenSet[int], Tuple[Tuple[int, Tuple[int, ...]], ...]]
START: Held = (frozenset(), frozenset(), ())


class _Landing(object):
    """What one cast gives and moves from one set of states."""

    def __init__(self, parts, part, held: Held, tracked: Set[int]):
        self.parts = parts
        self.sides = {"self": set(held[0]), "enemy": set(held[1])}
        self.standing = {number: list(gains) for number, gains in held[2]}
        self.tracked = tracked
        self.ap = 0
        self.raised: Set[str] = set()
        self._run(part)

    def _run(self, part):
        own, enemy = (frozenset(self.sides[side]) for side in ("self", "enemy"))
        for mine, theirs, op, arg in self.parts[part]:
            if (any((abs(state) in own) != (state > 0) for state in mine)
                    or any((abs(state) in enemy) != (state > 0) for state in theirs)):
                continue
            if op == gd.RUN:
                self._run(arg)
            elif op == gd.AP:
                self.ap += arg
            elif op == gd.RAISE and arg["stat"] != "ap":
                self.raised.add(arg["stat"])
            elif op == gd.RAISE:
                self._raise(arg)
            elif op == gd.STRIP:
                self.ap -= sum(self.standing.pop(arg, ()))
            elif op == gd.GIVE:
                self.sides[arg[0]].add(arg[1])
            elif op == gd.TAKE:
                self.sides[arg[0]] -= set(arg[1])

    def _raise(self, gain):
        gains = self.standing.setdefault(gain["by"], [])
        if "stack" not in gain or len(gains) < gain["stack"]:
            gains.append(gain["min"])
            self.ap += gain["min"]

    def held(self) -> Held:
        return (frozenset(self.sides["self"]), frozenset(self.sides["enemy"]),
                tuple(sorted((number, tuple(gains)) for number, gains in self.standing.items()
                             if number in self.tracked and gains)))


def _casts_allowed(level: Mapping[str, Any]) -> Optional[int]:
    limits = [int(level.get(field) or 0) for field in ("max_cast_per_turn", "max_cast_per_target")]
    if level.get("min_cast_interval"):
        limits.append(1)
    limits = [limit for limit in limits if limit]
    return min(limits) if limits else None


def _ap_paths(parts, part, path=frozenset()):
    """(signed states asked on the way, op, arg) of each AP this part leads to."""
    for mine, theirs, op, arg in parts[part]:
        asked = path | {("self", state) for state in mine} | {("enemy", state) for state in theirs}
        if op == gd.RUN:
            yield from _ap_paths(parts, arg, asked)
        elif op == gd.AP or op == gd.RAISE and arg["stat"] == "ap":
            yield asked, op, arg


def _waits_on_a_trigger(spells, spell) -> bool:
    """Whether a spell or one it runs gives its caster's side AP on an event after the cast."""
    for number, found in gd.spells_run(spells, [spell]).items():
        for effect in found["levels"][-1].get("effects") or []:
            if (effect.get("effect_id") in gd.GIVES_AP and not gd.gds._client_only(effect)
                    and gd._timing(effect) == "trigger"
                    and set(gd._tokens(effect.get("target_mask"))) & {"a", "c", "C"}):
                return True
    return False


def _behind_a_trigger(spells, spell) -> bool:
    """Whether a spell a cast runs on an event after it, whatever it runs in between, gives the caster's side AP."""
    read = set()
    waiting = [(spell.get("ankama_id"), level, False) for level in (spell.get("levels") or [])[-1:]]
    while waiting:
        number, level, late = waiting.pop()
        if (number, level.get("grade"), late) in read:
            continue
        read.add((number, level.get("grade"), late))
        for effect in level.get("effects") or []:
            if gd.gds._client_only(effect):
                continue
            after = late or gd._timing(effect) == "trigger"
            if (after and effect.get("effect_id") in gd.GIVES_AP
                    and set(gd._tokens(effect.get("target_mask"))) & {"a", "c", "C"}):
                return True
            if gd.wording_of(effect) == "#1":
                child, grade = _child_run(effect)
                waiting += [(child, found, after) for found in (spells.get(child) or {}).get("levels") or []
                            if found.get("grade") == grade]
    return False


def _child_run(effect) -> Tuple[Any, Any]:
    """(spell, grade) an effect runs or places."""
    dice = effect.get("dice") or {}
    child = dice.get("min")
    return (gd.gds.BOMB_SPELLS.get(child) if effect.get("effect_id") == gd.gds.BOMB_EFFECT_ID else child,
            dice.get("max"))


def _moved_on_an_event(spells, sources, level, number, placed, on_event=False) -> Set[int]:
    """The states a cast may move on an event after it, what it places and what it sets off included."""
    moved: Set[int] = set()
    read = set()
    waiting = [(level, number, key, on_event) for key in ("effects", "critical_effects")]
    while waiting:
        level, number, key, event = waiting.pop()
        if (number, level.get("grade"), key, event) in read:
            continue
        read.add((number, level.get("grade"), key, event))
        for effect in level.get(key) or []:
            timing, effect_id = gd._timing(effect), effect.get("effect_id")
            if gd.gds._client_only(effect) or timing == "later":
                continue
            late = event or timing == "trigger"
            moved |= placed.get(effect_id, set())
            if late and effect_id in (gd.GIVES_STATE, gd.REMOVES_STATE):
                moved.add(effect.get("value"))
            elif late and effect_id == gd.REMOVES_A_SPELL:
                moved |= sources.states_of(effect.get("value"))
            places = effect_id in gd.gds.PLACED_BY_EFFECT
            if effect_id in gd.LATER_PLACED or not places and gd.wording_of(effect) != "#1":
                continue
            child, grade = _child_run(effect)
            waiting += [(found, child, "effects", late or places)
                        for found in (spells.get(child) or {}).get("levels") or [] if found.get("grade") == grade]
    return moved


def _lost_later(spells, level, aim, seen) -> int:
    """AP the cast takes from its caster on a later turn."""
    lost = 0
    for effect in level.get("effects") or []:
        if gd.gds._client_only(effect):
            continue
        on_caster = gd.lands(effect, aim, gd.NOBODY, True).get("self", ("no", None))[0] is None
        if (effect.get("effect_id") == gd.LOSES_AP and on_caster
                and gd._timing(effect) == "later"):
            lost += (effect.get("dice") or {}).get("min") or 0
        elif on_caster and gd._timing(effect) is None:
            runs, why_not = gd.child_of(effect, gd.wording_of(effect), spells, seen)
            lost += sum(_lost_later(spells, child, "self", seen | {(number, child.get("grade"))})
                        for child, number in runs if not why_not)
    return lost


def _merged_states(tables: Mapping[Any, Sequence[Any]], count: int) -> List[int]:
    """The class of each state, two states no run of casts tells apart sharing one; the start state's is 0."""
    groups = [0] * count
    while True:
        seen: Dict[Any, int] = {}
        found = []
        for state in range(count):
            key = (groups[state],) + tuple(
                (table[state][0], table[state][2], groups[table[state][1]]) for table in tables.values())
            found.append(seen.setdefault(key, len(seen)))
        if len(seen) == len(set(groups)):
            return found
        groups = found


class ClassReader(object):
    """One class: the AP each cast gives from each set of states its casts can leave."""

    def __init__(self, spells, kinds, class_spells, hits: Set[int], buffs: Mapping[int, Set[str]],
                 needs_hold: bool = False, late_runs: bool = False):
        # Whether the turn makes a cast only in the states it needs
        self.needs_hold = needs_hold
        # Whether the AP a spell run on an event gives is named
        self.late_runs = late_runs
        self.spells = spells
        self.kinds = kinds
        self.hits = hits
        self.buffs = buffs
        self.class_spells = sorted((spells.get(spell.get("ankama_id"), spell) for spell in class_spells),
                                   key=gd.gds._sort_key)
        self.sources = gd.Sources(spells, kinds, self.class_spells)
        self.scripts = gd.Scripts(spells, kinds, self.sources,
                                  set().union(*buffs.values()) if buffs else set())
        self.not_counted: Dict[int, Set[str]] = {}
        self.unsettled: Dict[int, Dict[str, Set[int]]] = {}
        self.placed = {effect_id: self._states_of_the_placed(places) for effect_id, places in SETS_OFF.items()}
        self.casts: Dict[Tuple[int, int], Dict[str, Any]] = {}
        for spell in self.class_spells:
            for rank, level in enumerate(spell.get("levels") or []):
                self._read(spell, rank, level)
        self._trim()

    def _states_of_the_placed(self, places) -> Set[int]:
        """The states moved by whatever the class places with these effects."""
        return {state for spell in gd.spells_run(self.spells, self.class_spells).values()
                for level in spell.get("levels") or [] for effect in level.get("effects") or []
                if effect.get("effect_id") in places and not gd.gds._client_only(effect)
                for child, grade in [_child_run(effect)]
                for found in (self.spells.get(child) or {}).get("levels") or [] if found.get("grade") == grade
                for state in _moved_on_an_event(self.spells, self.sources, found, child, {}, True)}

    def _why_not(self, spell, *reasons):
        self.not_counted.setdefault(spell["ankama_id"], set()).update(reasons)

    def _gives_ap(self, parts) -> bool:
        return any(op == gd.RAISE or arg > 0 for part in parts for _asked, op, arg in _ap_paths(self.scripts.parts, part))

    def _read(self, spell, rank, level):
        number = spell["ankama_id"]
        faces = ["effects"]
        if level.get("critical_hit_probability") and level.get("critical_effects"):
            faces.append("critical_effects")
        aims = gd._aims(level)
        roots = {aim: [self.scripts._part(level, face, aim, True, frozenset(((number, level.get("grade")),)),
                                          Counter(), number) for face in faces] for aim in aims}
        by_chance, on_condition = gd.left_aside(
            self.spells, self.kinds, self.sources, set(),
            gd.Cast(self.spells, self.kinds, spell, level, aims[0] if aims else "enemy", None, self.sources))
        self._why_not(spell, *[why for why, found in ((CHANCE, by_chance), (CONDITION, on_condition))
                               if gd.AP in found])
        if not aims:
            return
        giving = [aim for aim in aims if self._gives_ap(roots[aim])]
        if number in self.hits:
            aim = "enemy" if "enemy" in aims else aims[0]
            if giving and aim not in giving:
                self._why_not(spell, OWN_AIM)
        else:
            aim = (giving or (aims if self.buffs.get(number) else aims[::-1]))[0]
        opens = gd.criterion_states(level.get("states_criterion"))
        if opens is None and aim in giving:
            self._why_not(spell, CONDITION)
        self.casts[(number, rank)] = {
            "spell": spell, "level": level, "aim": aim, "roots": roots[aim], "opens": opens,
            "moved": {CHANCE: {state for state in by_chance if isinstance(state, int)},
                      CONDITION: {state for state in on_condition if isinstance(state, int)},
                      TRIGGER: _moved_on_an_event(self.spells, self.sources, level, number, self.placed)}}

    def _trim(self):
        """Keeps the AP, the states it hangs on and what takes it back."""
        self.full = [list(part) for part in self.scripts.parts]
        # Run by no cast: without it a row asking for a doubted state would be dropped as never true
        self.scripts.parts.append([(frozenset(), frozenset(), gd.GIVE, (side, state, 0)) for side in ("self", "enemy")
                                   for state in sorted({state for cast in self.casts.values()
                                                        for moved in cast["moved"].values() for state in moved})])
        gives = {arg["by"] for cast in self.casts.values() for part in cast["roots"]
                 for _asked, op, arg in _ap_paths(self.full, part) if op == gd.RAISE}
        self.scripts.parts = [
            [found for found in part if found[2] != gd.ROW
             and not (found[2] == gd.RAISE and found[3]["stat"] != "ap")
             and not (found[2] == gd.STRIP and found[3] not in gives)] for part in self.scripts.parts]
        self.asks = {key: [asked for part in cast["roots"]
                           for asked, _op, _arg in _ap_paths(self.scripts.parts, part)]
                     for key, cast in self.casts.items()}
        # The rows of the cast itself read the states standing before it, those of the spells it runs do not
        self.asks_midway = {key: {abs(state) for part in cast["roots"] for _mine, _theirs, op, arg in self.scripts.parts[part]
                                  if op == gd.RUN for asked, _op, _arg in _ap_paths(self.scripts.parts, arg)
                                  for _side, state in asked} for key, cast in self.casts.items()}
        criteria = {state for key, cast in self.casts.items() if self.asks[key]
                    for needs, forbids in cast["opens"] or () for state in needs | forbids}
        matter = self.scripts.trim(set(), criteria)
        self.matter = {state for _side, state in matter}
        self.matter_to_self = {state for side, state in matter if side == "self"}
        for (number, _rank), cast in self.casts.items():
            for why, moved in cast["moved"].items():
                if moved & self.matter:
                    self.unsettled.setdefault(number, {}).setdefault(why, set()).update(moved & self.matter)
            cast["doubted"] = set().union(*cast["moved"].values()) & self.matter
        # A turn may begin in a state worn for good, so the boosts asking for one stay counted
        worn = {arg[1] for part in self.full for _mine, _theirs, op, arg in part
                if op == gd.GIVE and arg[0] == "self" and arg[2] < 0}
        self.full = [[(frozenset(state for state in mine if abs(state) in self.matter or state > 0 and state not in worn),
                       frozenset(state for state in theirs if abs(state) in self.matter or state > 0), op, arg)
                      for mine, theirs, op, arg in part] for part in self.full]
        strips = {key: {arg for part in cast["roots"] for _mine, _theirs, op, arg in self.scripts._ops_run(part)
                        if op == gd.STRIP} for key, cast in self.casts.items()}
        self.tracked = set()
        for key, cast in self.casts.items():
            allowed = _casts_allowed(cast["level"])
            for part in cast["roots"]:
                for _asked, op, arg in _ap_paths(self.scripts.parts, part):
                    if op == gd.RAISE and (
                            "stack" in arg and (allowed is None or allowed > arg["stack"])
                            or any(arg["by"] in found for other, found in strips.items() if other[0] != key[0])):
                        self.tracked.add(arg["by"])

    def _from(self, key, held: Held):
        """(AP, the states left or UNKNOWN, whether the buffs counted stay out) of one cast."""
        cast = self.casts[key]
        held = self._made_in(key, held)
        landings = [_Landing(self.scripts.parts, part, held, self.tracked) for part in cast["roots"]]
        ap = min(landing.ap for landing in landings)
        opens = cast["opens"]
        if ap > 0 and (opens is None or not any(needs <= held[0] and not forbids & held[0]
                                                for needs, forbids in opens)):
            ap = 0
        if self.asks_midway[key] & cast["doubted"]:
            ap = min(ap, 0)
        left = {landing.held() for landing in landings}
        after: Any = left.pop() if len(left) == 1 and not cast["doubted"] else UNKNOWN
        counted = self.buffs.get(key[0], set())
        bare = False
        if counted:
            able = {arg["stat"] for part in cast["roots"] for _mine, _theirs, op, arg in self._full_ops(part)
                    if op == gd.RAISE}
            landed = set.intersection(*(_Landing(self.full, part, held, self.tracked).raised
                                        for part in cast["roots"]))
            bare = bool(counted & able - landed)
        return ap, after, bare

    def _only_stands(self, key, order) -> bool:
        """Whether the cast gives no AP and leaves the states it was made in."""
        return all(self._from(key, held)[:2] == (0, self._made_in(key, held)) for held in order if held != UNKNOWN)

    def _made_in(self, key, held: Held) -> Held:
        opens = self.casts[key]["opens"]
        if not self.needs_hold or not opens:
            return held
        needed = frozenset.intersection(*(needs for needs, _forbids in opens))
        return (held[0] | needed & self.matter_to_self,) + held[1:]

    def _full_ops(self, part):
        for found in self.full[part]:
            yield found
            if found[2] == gd.RUN:
                yield from self._full_ops(found[3])

    def _from_unknown(self, key, known):
        asks = self.asks[key]
        sure = 0 if any(asks) else min(0 if found[2] else found[0] for found in known)
        return (min([sure] + [found[0] for found in known if found[0] < 0]), UNKNOWN,
                any(found[2] for found in known))

    def table(self) -> Optional[Dict[str, Any]]:
        """{states, steps, spells}, None for a class no cast of which gives its caster AP."""
        states: Dict[Any, int] = {START: 0}
        order: List[Any] = [START]
        found: Dict[Any, List[Any]] = {key: [] for key in self.casts}
        for held in order:
            if held == UNKNOWN:
                continue
            for key in self.casts:
                ap, after, bare = self._from(key, held)
                if after not in states:
                    states[after] = len(states)
                    order.append(after)
                    if len(states) > MOST_STATES:
                        raise SystemExit("spell %s: the AP of its class hangs on more than %d sets of states"
                                         % (key[0], MOST_STATES))
                found[key].append((ap, states[after], bare))
        if UNKNOWN in states:
            place = states[UNKNOWN]
            for key, steps in found.items():
                ap, after, bare = self._from_unknown(key, steps)
                steps.insert(place, (ap, place, bare))
        for key, steps in found.items():
            if self.asks[key] and not any(ap > 0 for ap, _after, _bare in steps):
                taken = any(op == gd.AP and arg < 0 for part in self.casts[key]["roots"]
                            for _asked, op, arg in _ap_paths(self.scripts.parts, part))
                self._why_not(self.casts[key]["spell"],
                              *([] if self.not_counted.get(key[0]) else [TAKEN_BACK if taken else STATE]))
        if not any(ap > 0 for steps in found.values() for ap, _after, _bare in steps):
            return None
        groups = _merged_states(found, len(order))
        idle = {number for number in {key[0] for key in found} - self.hits - set(self.buffs)
                if all(self._only_stands(key, order) for key in found if key[0] == number)}
        first = {group: groups.index(group) for group in set(groups)}
        tables = {key: tuple((steps[first[group]][0], groups[steps[first[group]][1]])
                             + ((BARE,) if steps[first[group]][2] else ())
                             for group in sorted(first)) for key, steps in found.items()}
        still = tuple((0, group) for group in sorted(first))
        places: Dict[Any, int] = {}
        out = []
        for spell in self.class_spells:
            number = spell["ankama_id"]
            ranks = [tables.get((number, rank), still) for rank in range(len(spell.get("levels") or []))]
            if number in idle or all(steps == still for steps in ranks):
                continue
            entry: Dict[str, Any] = {"spell_id": number, "name": gd.gds.pick_name(spell),
                                     "steps": [places.setdefault(steps, len(places)) for steps in ranks]}
            lost = [_lost_later(self.spells, self.casts[(number, rank)]["level"], self.casts[(number, rank)]["aim"],
                                frozenset()) if (number, rank) in self.casts else 0 for rank in range(len(ranks))]
            if any(lost):
                entry["lost_next_turn"] = lost
            out.append(entry)
        return {"states": [self._named(order[first[group]]) for group in sorted(first)],
                "steps": [[list(step) for step in steps] for steps in places], "spells": out}

    @staticmethod
    def _named(held) -> List[str]:
        if held == UNKNOWN:
            return [UNKNOWN]
        return (["caster %d" % state for state in sorted(held[0])]
                + ["target %d" % state for state in sorted(held[1])]
                + ["AP of %d" % number for number, _gains in held[2]])

    def named(self) -> List[Dict[str, Any]]:
        """The spells with AP this table leaves out, and why."""
        out = []
        for spell in self.class_spells:
            why = self.not_counted.get(spell["ankama_id"], set()) | (
                {TRIGGER} if _waits_on_a_trigger(self.spells, spell)
                or self.late_runs and _behind_a_trigger(self.spells, spell) else set())
            if why:
                out.append({"spell_id": spell["ankama_id"], "name": gd.gds.pick_name(spell), "why": sorted(why)})
        return out

    def leaving_unknown(self) -> List[Dict[str, Any]]:
        """The spells after which a state the AP of the class hangs on is no longer sure, with why."""
        return [{"spell_id": spell["ankama_id"], "name": gd.gds.pick_name(spell),
                 "states": {why: sorted(states) for why, states in self.unsettled[spell["ankama_id"]].items()}}
                for spell in self.class_spells if spell["ankama_id"] in self.unsettled]


def read(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]], game_version: str,
         spells_by_class: Mapping[str, Sequence[Any]], dofus2_rows: Iterable[Mapping[str, Any]] = (),
         needs_hold: bool = False, late_runs: bool = False) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """({class: AP table}, {class: spells with AP not counted}, {class: spells leaving a state unsure}) of one version."""
    gd.gds.CLIENT_ONLY_EFFECTS = frozenset()
    if dofus2_rows:
        gd._mark_client_only(all_spells, [{"effects": dofus2_rows}])
    spells = gd.gds._build_spell_lookup(all_spells)
    kinds = gd.kinds_by_wording(game_version)
    tables: Dict[str, Any] = {}
    named: Dict[str, Any] = {}
    unsure: Dict[str, Any] = {}
    for class_name in filter(class_data.__contains__, gd.gds.CHARACTER_CLASSES):
        hits: Set[int] = set()
        buffs: Dict[int, Set[str]] = {}
        for entry in spells_by_class.get(class_name) or []:
            for place, element in enumerate(entry.elements):
                element = element.strip("'")
                if element.startswith("buff_"):
                    buffs.setdefault(entry.ankama_id, set()).add(element[len("buff_"):])
                elif not (entry.heals and entry.heals[place:place + 1] == [True]):
                    hits.add(entry.ankama_id)
        reader = ClassReader(spells, kinds, class_data[class_name]["spells"], hits, buffs, needs_hold, late_runs)
        table = reader.table()
        if table:
            tables[class_name] = table
        left_out = reader.named()
        if left_out:
            named[class_name] = left_out
        if reader.unsettled:
            unsure[class_name] = reader.leaving_unknown()
    return tables, named, unsure
