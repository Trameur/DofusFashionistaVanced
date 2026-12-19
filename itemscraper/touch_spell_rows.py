# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Reads the Dofus Touch spell tables in the row shape the defence generator reads."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple

try:
    from . import generate_damage_spells as gds
    from . import get_spells_touch, touch_channels
except ImportError:
    import generate_damage_spells as gds
    import get_spells_touch
    import touch_channels

TABLES = (("Breeds", "fr"), ("Spells", "fr"), ("SpellLevels", "fr"), ("Effects", "en"),
          ("SpellStates", "fr"), ("SpellStates", "en"))

INCURABLE_NAME = "insoignable"
MARKUP = re.compile(r"<[^>]*>")

RUNS_A_SPELL = "#1"
SETS_A_COOLDOWN = 1045
GIVES_STATE, REMOVES_STATE = 950, 951
# A spell run on the fighter a row lands on, the caster of the first one not being kept
RUNS_ON_THE_FIGHTER = 792
AP_WORDINGS = {111: "#1 to #2 ap", 120: "+#1 to #2 ap", 168: "-#1 to #2 ap"}
KEEPS_THE_CASTER = frozenset((1160, 2160))
POWER, FINAL_DAMAGE = 17, "increases final damage inflicted by #1%"
MODERN_POWER, MODERN_FINAL_DAMAGE = 25, 107

ENEMY_PLAYER = frozenset("AH")
CASTER_LETTERS = frozenset("acC")
ALLY_LETTERS = frozenset("acCghlmisjdxn")
ENEMY_LETTERS = frozenset("AHLMISJDXN")
WHOLE_MAP_SIZE = 63
NOT_READ = "unread"

SIGNS = {
    "heal": {(2, 0)}, "heal_percent_max_hp": {(0, 0)}, "heal_transfer": {(0, 0)},
    "heal_splash": {(2, 0)}, "shield": {(0, 0)}, "shield_percent_level": {(0, 0)},
    "shield_share_hp": {(0, 0)}, "shield_splash": {(0, 0), (2, 96)},
    "heals": {(0, 49)}, "heals_received": {(0, 0)}, "received_multiplier": {(0, 0)},
    "damage_reduction": {(0, 16)}, "interception": {(0, 0)},
    "resist_kind": {(0, 0)}, "resist_kind_lost": {(0, 85), (0, 0)},
    "parry": {(0, 28)}, "parry_lost": {(0, 28)}, "dodge": {(0, 78)}, "dodge_lost": {(0, 78)},
    "vitality_percent": {(0, 11)}, "vitality_lost": {(0, 11)}, "erosion": {(0, 75)},
    "moved_less": {(0, 0)}, "blow_dodged": {(0, 0)},
}


def translated_mask(mask: Any) -> str:
    """The target mask in the modern letters, read as the Touch client reads it on the caster and on an enemy player."""
    tokens = [token.strip().lstrip("#") for token in str(mask or "a,A").split(",") if token.strip()]
    sides: List[str] = []
    tests: List[str] = []
    for token in tokens:
        star, letter, number = re.match(r"(\*?)([A-Za-z]*)(.*)$", token).groups()
        if letter in ("e", "E") and number:
            tests.append(star + letter + number)
        elif letter in ("P", "p"):
            tests.append(letter)
        elif letter in ("F", "R"):
            tests.append("F" + number)
        elif letter in ("f", "r", "z"):
            continue
        elif letter in ("v", "V"):
            tests.append(letter + number)
        elif letter in ALLY_LETTERS | ENEMY_LETTERS:
            sides.append(letter)
        else:
            tests.append(NOT_READ)
    if "g" in sides:
        sides = [letter for letter in sides if letter not in CASTER_LETTERS]
    if "P" in tests:
        sides = [letter for letter in sides if letter in ALLY_LETTERS]
    if "p" in tests:
        sides = [letter for letter in sides if letter not in CASTER_LETTERS]
    sides = ["A" if letter in ENEMY_PLAYER else {"n": "h"}.get(letter, letter) for letter in sides
             if letter in ALLY_LETTERS | ENEMY_PLAYER]
    tests = [test for test in tests if test not in ("P", "p")]
    return ",".join(dict.fromkeys(sides + tests))


def zone_of(raw: Optional[str]) -> Dict[str, Any]:
    raw = raw or "P"
    sizes = [int(part) if part.isdigit() else 0 for part in raw[1:].split(",")] if raw[1:] else []
    size = sizes[0] if sizes else 1
    least = sizes[1] if len(sizes) > 1 else 0
    shape = "A" if raw[0] == "C" and size >= WHOLE_MAP_SIZE and not least else raw[0]
    return {"shape": ord(shape), "param1": 0 if shape == "P" else size, "param2": least, "raw": raw}


def metadata_of(record: Mapping[str, Any], plain: Callable[[Optional[str]], str]) -> Dict[str, Any]:
    text = record.get("descriptionId") or ""
    characteristic = record.get("characteristic") or 0
    if plain(text) == FINAL_DAMAGE:
        characteristic = MODERN_FINAL_DAMAGE
    elif characteristic == POWER:
        characteristic = MODERN_POWER
    return {"category": record.get("category"), "characteristic": characteristic,
            "bonus_type": record.get("bonusType"), "description": {"en": text}}


def effect_row(raw: Mapping[str, Any], metadata: Mapping[int, Mapping[str, Any]], runs: Set[int]
               ) -> Dict[str, Any]:
    number = raw.get("effectId")
    low, high = raw.get("diceNum") or 0, raw.get("diceSide") or 0
    # These write their #1 in value
    if not low and not high and metadata[number]["characteristic"] == MODERN_FINAL_DAMAGE:
        low = raw.get("value") or 0
    if number not in runs | {GIVES_STATE} and number not in gds.PLACED_BY_EFFECT and high < low:
        high = 0
    return {"effect_id": number, "dice": {"min": low, "max": high}, "value": raw.get("value") or 0,
            "target_mask": translated_mask(raw.get("targetMask")), "triggers": raw.get("triggers") or "",
            "delay": raw.get("delay") or 0, "random": raw.get("random") or 0,
            "duration": raw.get("duration") or 0, "zone": zone_of(raw.get("rawZone")),
            "flags": gds.CLIENT_ONLY_FLAG if raw.get("isPreview") else 0,
            "sides_follow_the_caster": True, "keeps_the_caster": number in KEEPS_THE_CASTER,
            "locks": low if number == SETS_A_COOLDOWN and (raw.get("value") or 0) > 0 else None,
            "effect_metadata": metadata[number]}


def _runs_for(row: Mapping[str, Any], child: int, grade: int, also: str, metadata) -> Dict[str, Any]:
    tokens = [token for token in row["target_mask"].split(",") if token]
    return dict(row, effect_id=RUNS_ON_THE_FIGHTER, value=0, dice={"min": child, "max": grade}, duration=0,
                target_mask=",".join(dict.fromkeys(tokens + [also])), keeps_the_caster=False, locks=None, added=True,
                effect_metadata=metadata[RUNS_ON_THE_FIGHTER])


def _rows_of(spell: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [row for level in spell["levels"] for key in ("effects", "critical_effects") for row in level[key]]


def _attached_to(row: Mapping[str, Any], spells: Mapping[int, Any]) -> Optional[int]:
    child = row["dice"]["min"]
    return child if row["effect_id"] == GIVES_STATE and child and child in spells else None


def follow_attached(spells: Dict[int, Dict[str, Any]], first: Sequence[int],
                    metadata: Mapping[int, Mapping[str, Any]], runs: Set[int]) -> None:
    """Writes the spell a state row of these spells names in its dice as runs: its rows when the state is put, those waiting for Eo<state> when it is taken."""
    attached: Dict[int, Set[Tuple[int, int]]] = {}
    reached: Set[int] = set()
    waiting_spells = list(first)
    while waiting_spells:
        number = waiting_spells.pop()
        if number in reached or number not in spells:
            continue
        reached.add(number)
        for row in _rows_of(spells[number]):
            if _attached_to(row, spells):
                attached.setdefault(row["value"], set()).add((row["dice"]["min"], row["dice"]["max"]))
            if _attached_to(row, spells) or row["effect_id"] in runs or row["effect_id"] in gds.PLACED_BY_EFFECT:
                waiting_spells.append(row["dice"]["min"])
    left = {}
    for state, children in sorted(attached.items()):
        waiting = {}
        for child, grade in sorted(children):
            level = next((found for found in spells[child]["levels"] if found["grade"] == grade), None)
            rows = [row for row in (level or {}).get("effects") or []
                    if "Eo%d" % state in row["triggers"].split("|")]
            waiting[child, grade] = level, rows
        if not any(rows for _level, rows in waiting.values()):
            continue
        if len(waiting) > 1:
            raise SystemExit("state %d is left through several attached spells: %s" % (state, sorted(waiting)))
        (child, _grade), (level, rows) = waiting.popitem()
        level["effects"] = [row for row in level["effects"] if not any(row is other for other in rows)]
        left[state] = max(spells) + 1
        spells[left[state]] = {
            "ankama_id": left[state], "name_fr": spells[child]["name_fr"], "level_requirements": [1],
            "levels": [dict(level, grade=1, effects=[dict(row, triggers="I", duration=0) for row in rows],
                            critical_effects=[])]}
    for number in sorted(reached):
        for level in spells[number]["levels"]:
            for key in ("effects", "critical_effects"):
                out = list(level[key])
                for row in level[key]:
                    state = row["value"]
                    if _attached_to(row, spells):
                        out.append(_runs_for(row, row["dice"]["min"], row["dice"]["max"], "e%d" % state, metadata))
                    elif row["effect_id"] == REMOVES_STATE and state in left:
                        out.append(_runs_for(row, left[state], 1, "E%d" % state, metadata))
                level[key] = out


def criterion_of(level: Mapping[str, Any]) -> str:
    return "&".join(["HS=%d" % state for state in level.get("statesRequired") or []]
                    + ["HS!%d" % state for state in level.get("statesForbidden") or []])


def effect_rows(rows, metadata, runs) -> List[Dict[str, Any]]:
    return [effect_row(row, metadata, runs)
            for row in sorted(rows or [], key=lambda row: row.get("order") or 0)]


def level_row(raw, grade, metadata, runs) -> Dict[str, Any]:
    """One spell level; its critical rows stand for the normal ones it lacks, as the client plays them."""
    return {"grade": grade, "min_player_level": raw.get("minPlayerLevel"),
            "ap_cost": raw.get("apCost"),
            "range": {"min": raw.get("minRange") or 0, "max": raw.get("range") or 0},
            "max_cast_per_turn": raw.get("maxCastPerTurn"),
            "max_cast_per_target": raw.get("maxCastPerTarget"),
            "min_cast_interval": raw.get("minCastInterval"),
            "critical_hit_probability": raw.get("criticalHitProbability"),
            "max_stack": raw.get("maxStack"), "states_criterion": criterion_of(raw),
            "effects": effect_rows(raw.get("effects") or raw.get("criticalEffect"), metadata, runs),
            "critical_effects": effect_rows(raw.get("criticalEffect"), metadata, runs)}


def check_signs(tables: Mapping[Tuple[str, str], Mapping[str, Any]], kinds: Mapping[str, str],
                plain: Callable[[Optional[str]], str], used: Set[int]) -> None:
    """Stops when an effect the spells use reads as a kind that SIGNS does not give its (category, characteristic)."""
    for number in sorted(used):
        record = tables["Effects", "en"][str(number)]
        kind = kinds.get(plain(record.get("descriptionId")))
        sign = record.get("category"), record.get("characteristic") or 0
        if kind and sign not in SIGNS.get(kind, ()):
            raise SystemExit("effect %s reads as %s and has category %s, characteristic %s"
                             % ((number, kind) + sign))


def transformed(tables: Mapping[Tuple[str, str], Mapping[str, Any]],
                plain: Callable[[Optional[str]], str]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """({class: its spells}, every spell) of the raw tables."""
    metadata = {int(number): metadata_of(record, plain)
                for number, record in tables["Effects", "en"].items()}
    runs = {number for number, found in metadata.items()
            if plain(found["description"]["en"]) == RUNS_A_SPELL}
    levels = tables["SpellLevels", "fr"]
    spells = {}
    for number, raw in tables["Spells", "fr"].items():
        spells[int(number)] = {
            "ankama_id": int(number), "name_fr": raw.get("nameId") or "",
            "level_requirements": [max(1, int(levels[str(level)].get("minPlayerLevel") or 1))
                                   for level in raw.get("spellLevels") or [] if str(level) in levels],
            "levels": [level_row(levels[str(level)], place + 1, metadata, runs)
                       for place, level in enumerate(raw.get("spellLevels") or [])
                       if str(level) in levels]}
    follow_attached(spells, [spell for breed in get_spells_touch.CLASS_ID_TO_NAME
                             for spell in (tables["Breeds", "fr"].get(str(breed)) or {}).get("breedSpellsId") or []],
                    metadata, runs)
    classes = {}
    for breed, name in get_spells_touch.CLASS_ID_TO_NAME.items():
        record = tables["Breeds", "fr"].get(str(breed))
        if record:
            classes[name] = {"breed_id": breed, "spells": [
                spells[spell] for spell in record.get("breedSpellsId") or [] if spell in spells]}
    return classes, list(spells.values())


def incurable_states(tables: Mapping[Tuple[str, str], Mapping[str, Any]]) -> FrozenSet[int]:
    """The states Touch names unhealable: its state table has no flag for it."""
    found = frozenset(int(state) for state, record in tables["SpellStates", "fr"].items()
                      if INCURABLE_NAME in (record.get("nameId") or "").lower())
    if not found:
        raise SystemExit("no Touch state is named %s" % INCURABLE_NAME)
    return found


def state_names(tables: Mapping[Tuple[str, str], Mapping[str, Any]]) -> Dict[int, str]:
    names = {int(state): MARKUP.sub("", record.get("nameId") or "").strip()
             for state, record in tables["SpellStates", "en"].items()}
    return {state: name for state, name in names.items() if name}


def ap_back(game_version: str, tables: Mapping[Tuple[str, str], Mapping[str, Any]],
            bombs: Mapping[str, Mapping[str, Any]], by_class: Mapping[str, Sequence[Mapping[str, Any]]],
            taken_by_class: Optional[Mapping[str, Sequence[Mapping[str, Any]]]] = None
            ) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """gds.build_ap_back_map of a Touch version, by_class being its decoded damage spells, taken_by_class its debuffs raising damage."""
    try:
        from . import generate_defense_spells as gd
    except ImportError:
        import generate_defense_spells as gd
    for number, wording in AP_WORDINGS.items():
        record = tables["Effects", "en"].get(str(number)) or {}
        if gd.plain_wording(record.get("descriptionId")) != wording:
            raise SystemExit("effect %d no longer reads %r" % (number, wording))
    gds.AP_COST_GROWS = {}
    gds.AP_GAIN_FROM_THE_CARD = {}
    gds.BOMB_SPELLS = {int(monster): int(record.get("explodSpellId") or 0)
                       for monster, record in bombs.items()}
    class_data, all_spells = transformed(tables, gd.plain_wording)
    listed = {name: [SimpleNamespace(ankama_id=entry["id"], elements=entry["elements"], heals=None,
                                     level_requirements=entry["levels_req"]) for entry in entries]
              for name, entries in by_class.items()}
    for name, entries in (taken_by_class or {}).items():
        listed[name] += [SimpleNamespace(ankama_id=entry["spell_id"], elements=["taken"], heals=None,
                                         level_requirements=entry["levels"]) for entry in entries]
    found = gds.build_ap_back_map(class_data, all_spells, game_version, listed,
                                  needs_hold=True, late_runs=True)
    spells, levels = tables["Spells", "fr"], tables["SpellLevels", "fr"]
    barred = get_spells_touch.states_without_weapon(tables["SpellStates", "fr"])
    for name, table in found[0].items():
        hitting = [spells[str(entry.ankama_id)] for entry in listed[name]]
        alone = [entry for entry in table["spells"] if "casting" in entry]
        raws = [spells[str(entry["spell_id"])] for entry in alone]
        added = (get_spells_touch.tracked_caster_states(hitting + raws, levels, barred)
                 - get_spells_touch.tracked_caster_states(hitting, levels, barred))
        if added & get_spells_touch.asked_states(hitting, levels):
            raise SystemExit("%s: only a spell that lands no hit moves a caster state its hits ask for" % name)
        get_spells_touch.add_caster_states(alone, raws, spells, levels, hitting + raws, barred)
    return found


def read_tables(game_version: str, folder: Optional[Path] = None
                ) -> Dict[Tuple[str, str], Mapping[str, Any]]:
    """The tables of a Touch version, from a folder of saved ones or from its channel."""
    if folder is not None:
        return {(table, lang): json.loads((folder / ("%s_%s.json" % (table, lang))).read_text("utf-8"))
                for table, lang in TABLES}
    data_url, _assets = get_spells_touch.resolve_config(touch_channels.channel_of(game_version))
    return {(table, lang): get_spells_touch.fetch_table(data_url, table, lang)
            for table, lang in TABLES}
