# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Reads the Dofus Retro lang files in the row shape the defence generator reads."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, Optional, Sequence, Tuple

try:
    from . import generate_damage_spells as gds
    from . import get_spells_retro
except ImportError:
    import generate_damage_spells as gds
    import get_spells_retro

RUNS_A_SPELL = "#1"
TABLES = ("spells", "classes", "effects", "states")

INCURABLE_NAME = "insoignable"
HURTS_THE_CASTER = frozenset((89, 109))
PUNISHMENT = 788
GIVES_STATE, REMOVES_STATE = 950, 951
GIVES_AP, LOSES_AP = frozenset((111, 120)), 168
STEALS = "Vole "
VITALITY, POWER, DAMAGE, STATE = 11, 17, 80, 71
MODERN_CHARACTERISTIC = {POWER: 25, DAMAGE: 16}
CRITICAL_ROWS, NORMAL_ROWS = -2, -1
FORBIDDEN_STATES, NEEDED_STATES, ZONES, MAX_RANGE, MIN_RANGE = 3, 4, 5, 16, 17
ZONE_SIZES = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
WHOLE_MAP_SIZE = 63

# The files have no target mask: a text that names somebody else keeps the caster out, unless it says these words
THE_CASTER_TOO = {
    **get_spells_retro.BUFFS_THE_CASTER_TOO,
    # Feca, Immunite
    20: 'le lanceur ou un alli',
    # Eniripsa, Mot d'Altruisme
    139: 'et le lanceur du sort',
    # Pandawa, Stabilisation
    695: 'de tacler ses adversaires',
}
ANYONE, ENEMY, CASTER, TARGET, ALLY = "a,A", "A", "C", "a", "g"
NOT_READ = "a,A,unread"

SIGNS = {
    "heal": {("+", 82)}, "heal_transfer": {("/", 11)}, "steal_fixed": {("+", 11)},
    "heals": {("+", 49)}, "heal_or_harm": {("", 0)}, "hit_reduction": {("+", 6), ("/", 6)},
    "hit_reflected": {("", 31)}, "spell_reflected": {("", 30)}, "blow_dodged": {("", 92)},
    "resist_elements": {("+", 103)},
    "resist_percent_lost": {("-", 33), ("-", 34), ("-", 35), ("-", 36)},
    "vitality_points": {("+", 11)}, "vitality_when_hurt": {("+", 0)},
    "parry": {("+", 27), ("+", 28)}, "parry_lost": {("-", 27)}, "erosion": {("-", 75)},
}


class Effects(object):
    """The effects table and the two lists the client keeps beside it: what hits and what heals."""

    def __init__(self, table: Mapping[str, Any]):
        self.records = {int(number): record for number, record in table["E"].items()}
        self.hits = frozenset(table["EDMG"].values())
        self.heals = frozenset(table["EHEL"].values())
        self.heal_texts = {self.records[number]["d"] for number in self.heals}
        self.boosts = frozenset(number for number, record in self.records.items()
                                if record.get("f") and record.get("c") != VITALITY)

    def text(self, number: int) -> str:
        return (self.records.get(number) or {}).get("d") or ""

    def steals(self, number: int) -> bool:
        return number in self.hits and self.text(number).startswith(STEALS)


def names_somebody_else(spell_id: int, text: str) -> List[str]:
    """The words of a description that keep its caster out, none when it names the caster as well."""
    lowered = text.lower()
    quote = THE_CASTER_TOO.get(spell_id)
    if quote is not None:
        if quote.lower() not in lowered:
            raise SystemExit("retro spell %s no longer says %r; read it again before trusting that its "
                             "caster is among those it reaches" % (spell_id, quote))
        return []
    return [word for word in get_spells_retro.SOMEBODY_ELSE if word in lowered]


def who_it_reaches(number: int, beside: Sequence[int], effects: Effects, others: Sequence[str],
                   least_range: int) -> str:
    """The target mask of one row, from the rows cast with it and the spell's description."""
    sign = (effects.records.get(number) or {}).get("o")
    if number in effects.heals:
        if least_range:
            return ENEMY if "ennemi" in others else ALLY
        if any(other in effects.heals | effects.hits | HURTS_THE_CASTER for other in beside):
            return NOT_READ
        return ALLY if others else ANYONE
    if effects.text(number) in effects.heal_texts:
        return NOT_READ
    if effects.steals(number):
        return NOT_READ if HURTS_THE_CASTER & set(beside) or {"invocation", "alli"} & set(others) else ANYONE
    if effects.text(number).startswith(STEALS):
        return NOT_READ
    if number in effects.hits | {GIVES_STATE, REMOVES_STATE, LOSES_AP}:
        return ANYONE
    if sign == "-":
        return ENEMY
    if number in GIVES_AP | effects.boosts and HURTS_THE_CASTER & set(beside):
        return NOT_READ
    if others:
        return ALLY
    return TARGET if least_range else CASTER


def zone_of(raw: str) -> Dict[str, Any]:
    size = ZONE_SIZES.index(raw[1])
    shape = "A" if raw[0] == "C" and size >= WHOLE_MAP_SIZE else raw[0]
    return {"shape": ord(shape), "param1": 0 if shape == "P" else size, "param2": 0, "raw": raw}


def metadata_of(number: int, effects: Effects) -> Dict[str, Any]:
    record = effects.records.get(number) or {}
    characteristic = record.get("c") if record.get("f") or record.get("c") == STATE else None
    return {"category": 2 if number in effects.hits or effects.text(number).startswith("Dommages") else 0,
            "characteristic": MODERN_CHARACTERISTIC.get(characteristic, characteristic),
            "bonus_type": 1 if record.get("o") == "+" else 0, "description": {"en": effects.text(number)}}


def effect_row(raw: Sequence[Any], beside: Sequence[int], zone: str, effects: Effects,
               others: Sequence[str], least_range: int) -> Dict[str, Any]:
    chance, duration, third, second, first, number = raw[-6:]
    low, high = first or 0, second or 0
    if isinstance(raw[0], str):
        low, high = get_spells_retro.dice_range(raw[0])
    metadata = metadata_of(number, effects)
    if number == PUNISHMENT:
        low = high
        metadata["description"] = {"en": "%s (%s)" % (effects.text(number), effects.text(first))}
    mask = who_it_reaches(number, beside, effects, others, least_range)
    drawn = 0 < (chance or 0) < 100 or number in GIVES_AP | {LOSES_AP} and (high or low) != low
    later = duration and number in effects.heals | effects.hits and mask != NOT_READ
    return {"effect_id": number, "dice": {"min": low, "max": high}, "value": third or 0,
            "target_mask": mask, "triggers": "TB" if later else "I", "delay": 0,
            "random": chance or 1 if drawn else 0, "duration": duration or 0, "zone": zone_of(zone),
            "flags": 0, "effect_metadata": metadata}


def criterion_of(level: Sequence[Any]) -> str:
    return "&".join(["HS=%d" % state for state in level[NEEDED_STATES]]
                    + ["HS!%d" % state for state in dict.fromkeys(level[FORBIDDEN_STATES])])


def level_row(level: Sequence[Any], rank: int, asked: int, effects: Effects, others: Sequence[str]
              ) -> Dict[str, Any]:
    """One rank of a spell; its zones are written one after the other, the normal rows first."""
    normal, critical = level[NORMAL_ROWS] or [], level[CRITICAL_ROWS] or []
    zones = [level[ZONES][place:place + 2] for place in range(0, len(level[ZONES]), 2)]
    if len(zones) != len(normal) + len(critical):
        raise SystemExit("%d zones for %d rows" % (len(zones), len(normal) + len(critical)))

    def rows_of(rows, zones):
        return [effect_row(row, [other[-1] for other in rows if other is not row], zone, effects, others,
                           level[MIN_RANGE]) for row, zone in zip(rows, zones)]

    casting = get_spells_retro.decode_casting(level)
    return {"grade": rank, "min_player_level": asked, "ap_cost": casting.get("ap"),
            "range": {"min": level[MIN_RANGE], "max": level[MAX_RANGE]},
            "max_cast_per_turn": casting.get("per_turn"), "max_cast_per_target": casting.get("per_target"),
            "min_cast_interval": casting.get("cooldown"), "critical_hit_probability": casting.get("crit"),
            # No source says a second cast of a boost adds to the first
            "max_stack": 1, "states_criterion": criterion_of(level), "effects": rows_of(normal, zones),
            "critical_effects": rows_of(critical, zones[len(normal):])}


def spell_of(number: int, raw: Mapping[str, Any], effects: Effects) -> Dict[str, Any]:
    ranks = [(rank, raw[key]) for rank, key in enumerate(get_spells_retro.LEVELS, 1)
             if isinstance(raw.get(key), list)]
    asked = get_spells_retro._level_req(
        [level[get_spells_retro.LEVEL_REQ_SLOT] for _rank, level in ranks], raw.get("n"))
    others = names_somebody_else(number, raw.get("d") or "")
    return {"ankama_id": number, "name_fr": raw.get("n") or "", "level_requirements": asked,
            "levels": [level_row(level, rank, least, effects, others)
                       for (rank, level), least in zip(ranks, asked)]}


def transformed(tables: Mapping[str, Mapping[str, Any]]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """({class: its spells}, every spell they are or place) of the lang files."""
    effects, raws = Effects(tables["effects"]), tables["spells"]["S"]
    listed = {name: (tables["classes"]["G"].get(str(breed)) or {}).get("s") or []
              for breed, name in get_spells_retro.CLASS_ID_TO_NAME.items()}
    spells: Dict[int, Dict[str, Any]] = {}
    waiting = [number for numbers in listed.values() for number in numbers]
    while waiting:
        number = waiting.pop()
        if number in spells or str(number) not in raws:
            continue
        spells[number] = spell_of(number, raws[str(number)], effects)
        waiting += [row["dice"]["min"] for level in spells[number]["levels"]
                    for key in ("effects", "critical_effects") for row in level[key]
                    if row["effect_id"] in gds.PLACED_BY_EFFECT or effects.text(row["effect_id"]) == RUNS_A_SPELL]
    return ({name: {"breed_id": breed, "spells": [spells[number] for number in listed[name] if number in spells]}
             for breed, name in get_spells_retro.CLASS_ID_TO_NAME.items()}, list(spells.values()))


def check_signs(tables: Mapping[str, Mapping[str, Any]], spells: Sequence[Mapping[str, Any]],
                kind_of: Callable[[Mapping[str, Any]], Optional[str]]) -> None:
    """Stops when an effect the spells use reads as a kind that SIGNS does not give its (sign, characteristic)."""
    effects = Effects(tables["effects"])
    for row in (row for spell in spells for level in spell["levels"]
                for key in ("effects", "critical_effects") for row in level[key]):
        record = effects.records[row["effect_id"]]
        kind, sign = kind_of(row), (record.get("o"), record.get("c"))
        if kind and sign not in SIGNS.get(kind, ()):
            raise SystemExit("effect %s reads as %s and has sign %r, characteristic %s"
                             % ((row["effect_id"], kind) + sign))


def state_names(tables: Mapping[str, Mapping[str, Any]]) -> Dict[int, str]:
    return {int(state): record["n"] for state, record in tables["states"]["ST"].items() if record.get("n")}


def incurable_states(tables: Mapping[str, Mapping[str, Any]]) -> FrozenSet[int]:
    """The states Retro names unhealable: its state table has no flag for it."""
    found = frozenset(state for state, name in state_names(tables).items() if INCURABLE_NAME in name.lower())
    if not found:
        raise SystemExit("no Retro state is named %s" % INCURABLE_NAME)
    return found


def read_tables(folder: Path) -> Dict[str, Mapping[str, Any]]:
    """The French lang files of a release, the only language every one of them is read in, each class with its special spell."""
    tables = {table: json.loads((folder / ("%s_fr.json" % table)).read_text("utf-8")) for table in TABLES}
    taught = get_spells_retro.read_taught_spells(tables["spells"]["S"], folder)
    tables["classes"] = {"G": get_spells_retro.with_special_spells(tables["classes"]["G"], taught)}
    return tables
