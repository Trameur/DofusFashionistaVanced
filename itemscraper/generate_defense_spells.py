#!/usr/bin/env python3
"""Writes what each class spell heals, shields or protects, read from one version's own client files, and the rows nothing reads."""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple

try:
    from . import generate_damage_spells as gds
    from . import retro_release, retro_spell_rows, touch_spell_rows
except ImportError:
    import generate_damage_spells as gds
    import retro_release
    import retro_spell_rows
    import touch_spell_rows

ROOT = Path(__file__).resolve().parents[1]

DAMAGE = "damage"
DEFENSIVE = "defensive"
UNCLASSIFIED = "unclassified"

_ELEMENTS = {"water": "water", "earth": "earth", "air": "air", "fire": "fire",
             "neutral": "neut", "best": "best", "eau": "water", "terre": "earth", "feu": "fire",
             "neutre": "neut", "rendus": "fire"}

_SHARED_WORDINGS = {
    "heal_percent_max_hp": ("heal: #1 to #2% of max hp",),
    "heal_transfer": ("transfers #1 to #2% of own hp",),
    "heal_percent_suffered": ("heals #1 to #2% of damage suffered",),
    "heal_percent_inflicted": ("heals #1 to #2% of damage inflicted",),
    "shield_percent_level": ("#1 to #2% of level to shield",),
    "shield_percent_hp": ("#1 to #2% of hp to shield",),
    "final_heals": ("increases final healing applied by #1%",),
    "heals": ("#1 to #2 heal",),
    "heals_received": ("heals received x#1%",),
    "received_multiplier": ("x#1% damage sustained",),
    "shield": ("#1 to #2 shield",),
    "resist_percent": ("#1 to #2% resistance",) + tuple(
        "#1 to #2%% %s resistance" % name for name in ("earth", "water", "air", "fire")),
    "resist_percent_lost": tuple("-#1 to -#2%% %s resistance" % name
                                 for name in ("earth", "water", "air", "fire", "neutral")),
    "resist_kind": ("#1 to #2 pushback resistance", "#1 to #2 critical resistance",
                    "#1 to #2% melee resistance"),
    "resist_kind_lost": ("-#1 to -#2 pushback resistance", "-#1 to -#2 critical resistance",
                         "-#1 to -#2% melee resistance", "-#1 to -#2% ranged resistance"),
    "parry": ("#1 to #2 ap parry", "#1 to #2 mp parry"),
    "parry_lost": ("-#1 to -#2 ap parry", "-#1 to -#2 mp parry"),
    "dodge": ("#1 to #2 dodge",),
    "dodge_lost": ("-#1 to -#2 dodge",),
    "vitality_percent": ("#1 to #2% vitality",),
    "vitality_lost": ("-#1 to -#2% vitality",),
    "erosion": ("#1 to #2% erosion",),
}
_MODERN_WORDINGS = dict(
    _SHARED_WORDINGS,
    heal=tuple("#1 to #2 %s heals" % name
               for name in ("water", "earth", "air", "fire", "best-element")),
    heal_attacker=("heals on the attacker: #1% of damage",),
    damage_reduction=("-#1 to #2 damage received",),
    interception=("intercepts damage",),
    damage_shared=("shares damage",),
    spell_base_heals=("#1: +#3 base heals",),
    final_heals_lost=("-#1% final heals",),
    resist_kind=_SHARED_WORDINGS["resist_kind"] + ("#1 to #2% ranged resistance",),
)
_DOFUS2_WORDINGS = dict(
    _SHARED_WORDINGS,
    heal=tuple("#1 to #2 (%s healing)" % name
               for name in ("water", "earth", "air", "fire", "best element")),
    heal_attacker=("heals the attacker by #1 to #2% of damage suffered",),
    damage_reduction=("reduces damage by #1 to #2",),
    interception=("damage interception",),
    damage_shared=("damage sharing",),
    dodge_lost=_SHARED_WORDINGS["dodge_lost"] + ("-#1 to -#2% dodge",),
)
_TOUCH_WORDINGS = dict(
    {kind: _SHARED_WORDINGS[kind] for kind in (
        "heal_percent_max_hp", "shield_percent_level", "heals_received", "received_multiplier",
        "shield", "dodge", "vitality_percent", "vitality_lost", "erosion")},
    heal=tuple("#1 to #2 hp restored (%s)" % name
               for name in ("water", "earth", "fire", "best element")),
    heal_transfer=("gives #1 to #2% of own hp",),
    heal_splash=("splash healing (#1% of damage inflicted)",),
    shield_splash=("shield splash (#1% of damage inflicted)",),
    shield_share_hp=("#1 to #2% of hp to shield",),
    heals=("#1 to #2 heals",),
    damage_reduction=("reduces damage by #1 to #2",),
    interception=("damage interception",),
    moved_less=("decreases movements suffered by #3",),
    blow_dodged=("parry #1% of hits by stepping back #2 cell(s)",),
    resist_kind=("#1 to #2% melee resistance",),
    resist_kind_lost=("-#1 to #2 collision resistance", "-#1 to -#2% spell resistance"),
    parry=("#1 to #2 mp parry",),
    parry_lost=("-#1 to #2 mp parry",),
    dodge_lost=("-#1 to #2 dodge",),
)
_RETRO_WORDINGS = {
    "heal": ("pdv rendus : #1 \u00e0 #2",),
    "heal_transfer": ("donne #1 \u00e0 #2 % de sa vie",),
    "steal_fixed": ("vole #1 \u00e0 #2 pdv (fixe)",),
    "heals": ("+#1 \u00e0 #2 de soins",),
    "heal_or_harm": ("#3% dommages subis x#1, sinon soign\u00e9 de x#2",),
    "hit_reduction": ("dommages r\u00e9duits de #1 \u00e0 #2", "r\u00e9duction magique de #1 \u00e0 #2",
                      "r\u00e9duction physique de #1 \u00e0 #2"),
    "hit_reflected": ("dommages retourn\u00e9s : #1 \u00e0 #2",),
    "spell_reflected": ("renvoie un sort de niveau #2 maximum",),
    "blow_dodged": ("esquive #1% des coups en reculant de #2 case",),
    "resist_elements": ("#1 \u00e0 #2 % de r\u00e9sistance \u00e9l\u00e9mentaire",),
    "resist_percent_lost": tuple("+#1 \u00e0 #2 %% de faiblesse face %s" % name for name in (
        "\u00e0 la terre", "\u00e0 l'eau", "\u00e0 l'air", "au feu")),
    "vitality_points": ("+#1 \u00e0 #2 en vitalit\u00e9",),
    "vitality_when_hurt": ("ch\u00e2timent de #2 sur #3 tour (pdv rendus : #1 \u00e0 #2)",),
    "parry": ("+#1 \u00e0 #2% de chance d'esquiver les pertes de pa",
              "+#1 \u00e0 #2% de chance d'esquiver les pertes de pm"),
    "parry_lost": ("-#1 \u00e0 #2% de chance d'esquiver les pertes de pa",),
    "erosion": ("+#1 \u00e0 #2% de d\u00e9g\u00e2ts subis permanents",),
}
TOUCH_VERSIONS = ("touch", "touchbeta")
RETRO_VERSIONS = tuple(retro_release.VERSION_KEYS.values())
WORDINGS_BY_VERSION = {"dofus3": _MODERN_WORDINGS, "beta": _MODERN_WORDINGS,
                       "dofus2": _DOFUS2_WORDINGS}
WORDINGS_BY_VERSION.update((version, _TOUCH_WORDINGS) for version in TOUCH_VERSIONS)
WORDINGS_BY_VERSION.update((version, _RETRO_WORDINGS) for version in RETRO_VERSIONS)

TURN_KINDS = frozenset(("heal", "heal_percent_max_hp", "shield", "shield_percent_level",
                        "shield_percent_hp"))
STEAL = "steal"
STEAL_WORDING = re.compile(r"\b(water|earth|air|fire|neutral|best)[ -](?:element )?steal\)?$"
                           r"|^vole .* pdv \((?:eau|terre|air|feu|neutre)\)$")

DAMAGE_WORDINGS = re.compile(
    r"\bsteal$|\((?:[\w-]+ )+steal\)$|\(best element\)$|^-#1 to -?#2% hp$|^pushes back #1 cell(?:\(s\))?$"
    r"|damage(?:: | \(|$)|\bdamage\)$|as neutral damage$|^reflects .* of damage suffered$"
    r"|^dommages (?:pour le lanceur )?: |^vole .* pdv \((?:eau|terre|air|feu|neutre)\)$")
NAMES_A_DEFENCE = re.compile(
    r"heal|shield|\bhp\b|vitality|resist|parry|dodge|erosion|sustain|received|suffered|intercept"
    r"|shar(?:es|ing)|reduces damage"
    r"|\bpdv\b|soin|soign|vitalit|r\u00e9sist|faiblesse|r\u00e9dui|r\u00e9duction|retourn|renvoie|esquiv|subis")
NAMES_NO_DEFENCE = ("threshold: #1 hp", "#1 pa utilis\u00e9s font perdre #2 pdv",
                    "invoque le dernier alli\u00e9 mort avec #1 \u00e0 #2 % de ses pdv")

NAMED_RESISTANCE = re.compile(r"(\w+) resistance$")
_SPRITE = re.compile(r"<sprite[^>]*>")
_RANGE = re.compile(r"\{\{?~1~2 ([^}]*)\}\}?")
_PLURAL = re.compile(r"\{\{?~[^}]*\}\}?")

LATER_TRIGGERS = frozenset(("TB", "TE"))
HIT_IN = {"DN": "neut", "DE": "earth", "DF": "fire", "DW": "water", "DA": "air"}
LATER_PLACED = frozenset((401, 402))
GIVES_STATE, REMOVES_STATE, REMOVES_A_SPELL = 950, 951, gds.REMOVES_SPELL_EFFECTS_EFFECT_ID
REMOVES_AN_EFFECT = 2945
WHILE_HURT = re.compile(r"^\*?V(\d+)$")
GIVES_AP = frozenset((gds.GIVES_AP_EFFECT_ID, 120))
LOSES_AP = 168
SETS_A_COOLDOWN = 1045
# Run on an enemy by one of these, every heal and shield a spell masks C is on its caster's own card: Cleaver, Tribute
KEEPS_THE_CASTER = frozenset((1160, 2960))
# The target casts the spell: 13274 grade 2 takes off its C the very state 3717 the 2792 row running it asks of the
# target, and 13558 asks of its C the missing state 256 the 792 row running it asks of the Tree
CAST_BY_THE_TARGET = frozenset((792, 2792))
STATS_NO_HEAL_READS = frozenset(("vit", "pshdam"))
CASTER_IN_THE_ZONE = frozenset("ac")
WHOLE_MAP_SHAPES = frozenset("aA")
SHAPES_WITHOUT_CENTRE = frozenset("IZOQ#")
SUMMON_LETTERS = frozenset("jJiI")
CRITERION_TOKENS = re.compile(r"HS[=!]\d+|[&|()]|[^&|()]+")
CRITERION_STATE = re.compile(r"^HS([=!])(\d+)$")
ELEMENT_STATS = {"neut": "str", "earth": "str", "fire": "int", "water": "cha", "air": "agi"}
INTERNAL_NAME = re.compile(r"^\[!\]")
# 2.73 Flamethrower "applies the Fire state", and its one row that does asks this of the caster
PLAYED_BY_A_CHARACTER = "*h"
# Dofus 3 3.8.4.9 adds "imp" to 60 rows the Beta writes without it, and no file says what it asks
UNEXPLAINED_TOKENS = frozenset(("imp",))
MAX_DEPTH = 8
# Ecaflip: a hand of four cards and the cast that plays it are five casts, which leave no AP to heal with
MOST_CASTS_FOLLOWED = 4
# Ecaflip, All or Nothing: gives back any of the sixteen cards on the table
MOST_STATES_PUT = 6
# Run by 23801, and in no file of 2.73.3.14
ABSENT_SPELLS = {"dofus2": frozenset((30610,))}
ABSENT_CLASSES = {"dofus2": frozenset(("Bellaphone",))}


def plain_wording(text: Optional[str]) -> str:
    """The English label without sprites and plural marks, ranges spelled out."""
    text = _SPRITE.sub("", text or "")
    text = _RANGE.sub(r" \1", text)
    text = _PLURAL.sub("", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def wording_of(effect: Mapping[str, Any]) -> str:
    metadata = effect.get("effect_metadata") or {}
    return plain_wording((metadata.get("description") or {}).get("en"))


def kinds_by_wording(game_version: str) -> Dict[str, str]:
    return {wording: kind for kind, wordings in WORDINGS_BY_VERSION[game_version].items()
            for wording in wordings}


def _unread_reason(effect: Mapping[str, Any], wording: str, spells: Mapping[int, Any]) -> str:
    metadata = effect.get("effect_metadata") or {}
    if wording == "#1" and (effect.get("dice") or {}).get("min") in spells:
        return "runs another spell, whose own rows are read"
    if wording in ("", "-"):
        return "no text in the client"
    if wording.startswith("#1 pa utilis"):
        return "a poison, on the fighter who spends AP"
    if re.match(r"(?:places|summons|creates|summon |kills the target (?:and|to) replace|pose un|invoque|cr\u00e9e un)",
                wording):
        return "places or summons something"
    if wording in NAMES_NO_DEFENCE:
        return "a marker that names HP and changes none"
    if metadata.get("characteristic") == 71:
        return "gives or removes a state"
    if metadata.get("characteristic"):
        return "changes a characteristic that is no defence"
    if metadata.get("category") == 3:
        return "changes another spell"
    if re.search(r"teleport|cell|switch|position|carries|throws|follows|t\u00e9l\u00e9porte|\bcase|les places|un joueur$",
                 wording):
        return "moves a fighter"
    return "no characteristic and no defence in its text"


def classify(effect: Mapping[str, Any], kinds: Mapping[str, str], spells: Mapping[int, Any]
             ) -> Tuple[str, str]:
    """(damage, defensive or unclassified; the kind, or why nothing reads it) of one effect row."""
    wording = wording_of(effect)
    kind = kinds.get(wording)
    if kind:
        return DEFENSIVE, kind
    if DAMAGE_WORDINGS.search(wording) and (
            (effect.get("effect_metadata") or {}).get("category") == 2
            or wording.startswith("pushes back")):
        return DAMAGE, wording
    if NAMES_A_DEFENCE.search(wording) and wording not in NAMES_NO_DEFENCE:
        raise SystemExit("effect %s reads %r, which names a defence no kind covers"
                         % (effect.get("effect_id"), wording))
    return UNCLASSIFIED, _unread_reason(effect, wording, spells)


def raised_stat(effect: Mapping[str, Any], kind: Optional[str]) -> Optional[str]:
    """The stat a row raises on the fighter it lands on, as the damage tables name it."""
    if kind == "heals":
        return "heals"
    token = gds._stat_buff_token(dict(effect, target_mask="C"))
    stat = token and token[len("buff_"):]
    return None if stat in STATS_NO_HEAL_READS else stat


def spells_run(spells: Mapping[int, Any], first: Sequence[Mapping[str, Any]]) -> Dict[int, Any]:
    """{id: spell} of these spells and of every spell their rows run."""
    out: Dict[int, Any] = {}
    waiting = list(first)
    while waiting:
        spell = waiting.pop()
        if spell.get("ankama_id") in out:
            continue
        out[spell.get("ankama_id")] = spell
        waiting += [spells[child] for level in spell.get("levels") or []
                    for key in ("effects", "critical_effects") for effect in level.get(key) or []
                    for child in [(effect.get("dice") or {}).get("min")]
                    if child in spells and (wording_of(effect) == "#1"
                                            or effect.get("effect_id") in gds.PLACED_BY_EFFECT)]
    return out


class Sources(object):
    """Which spells of a class give each state, which shields, boosts and AP effect 406 can take off with their spell, and whose base heals are raised."""

    def __init__(self, spells, kinds, first):
        self.givers: Dict[int, Set[int]] = {}
        removed: Set[int] = set()
        lasting: Set[int] = set()
        self.raised: Set[int] = set()
        for number, spell in spells_run(spells, first).items():
            for level in spell.get("levels") or []:
                for effect in level.get("effects") or []:
                    if gds._client_only(effect):
                        continue
                    kind = kinds.get(wording_of(effect))
                    if effect.get("effect_id") == GIVES_STATE:
                        self.givers.setdefault(effect.get("value"), set()).add(number)
                    elif effect.get("effect_id") == REMOVES_A_SPELL:
                        removed.add(effect.get("value"))
                    elif (kind in TURN_KINDS and kind.startswith("shield") or raised_stat(effect, kind)
                          or kind == "spell_base_heals"
                          or effect.get("effect_id") in GIVES_AP and effect.get("duration")):
                        lasting.add(number)
                    if kind == "spell_base_heals":
                        self.raised.add((effect.get("dice") or {}).get("min"))
        self.strippable = removed & lasting

    def states_of(self, number):
        """The states only this spell gives."""
        return {state for state, givers in self.givers.items() if givers == {number}}


def check_wordings(game_version: str, wordings_seen: Set[str]) -> None:
    """Stops when a wording the kinds rest on is gone from the client."""
    gone = sorted(set(kinds_by_wording(game_version)) - wordings_seen)
    if gone:
        raise SystemExit("%s no longer words an effect as: %s" % (game_version, "; ".join(gone)))


def _tokens(mask: Any) -> List[str]:
    out, depth, token = [], 0, ""
    for char in str(mask or "") + ",":
        if char == "," and not depth:
            if token.strip():
                out.append(token.strip())
            token = ""
            continue
        depth += (char == "{") - (char == "}")
        token += char
    return out


Blocked = FrozenSet[Tuple[str, int]]


def _test_fails(token: str, fighter: str, held: Mapping[str, Set[int]], blocked: Set[Tuple[str, int]]
                ) -> Optional[str]:
    """Why one test of a target mask fails on the fighter it reads, None when it holds."""
    about = "self" if token.startswith("*") else fighter
    body = token.lstrip("*")
    letter, number = body[:1], body[1:]
    if letter in "eE" and number.isdigit():
        if (int(number) in held[about]) == (letter == "E"):
            return None
        blocked.add((about, int(number) if letter == "E" else -int(number)))
        return "state"
    if letter == "f" and number.isdigit():
        return None
    if letter == "F" and number.isdigit() or body == "P":
        return "summon"
    if body in ("p", "r") or body in UNEXPLAINED_TOKENS or token == PLAYED_BY_A_CHARACTER:
        return None
    if letter in "vV" and number.isdigit():
        return "life"
    if body.startswith("Ct"):
        return "counter"
    return "condition"


SIDE_LETTERS = frozenset("acCAgsmljidhSMLJIDHx")


def _shape_of(zone: Mapping[str, Any]) -> str:
    shape = zone.get("shape")
    return chr(shape) if shape else (zone.get("raw") or "P")[:1]


def lands(effect: Mapping[str, Any], target: str, held: Mapping[str, Set[int]], sure: bool
          ) -> Dict[str, Tuple[Optional[str], Blocked]]:
    """{fighter the row lands on: (why it does not, or None, the states that stop it)} for a cast aimed at target."""
    tokens = _tokens(effect.get("target_mask"))
    sides = {token for token in tokens if len(token) == 1 and token in SIDE_LETTERS}
    tests = [token for token in tokens if token not in sides]
    zone = effect.get("zone") or {}
    shape = _shape_of(zone)
    whole_map = shape in WHOLE_MAP_SHAPES
    centre = shape not in SHAPES_WITHOUT_CENTRE and not (
        shape in "CX+T*G" and (zone.get("param2") or 0) > 0)
    around = shape != "P" and (zone.get("param1") or 0) > 0
    out: Dict[str, Tuple[Optional[str], Blocked]] = {}

    def tried(fighter):
        blocked: Set[Tuple[str, int]] = set()
        failed = [why for why in (_test_fails(token, fighter, held, blocked)
                                  for token in tests) if why]
        out[fighter] = (min(failed, key=_WORST_FIRST.index) if failed else None, frozenset(blocked))

    if "C" in sides:
        tried("self")
        if not sure and target == "enemy" and out["self"][0] is None:
            out["self"] = ("whose", frozenset())
    elif sides & CASTER_IN_THE_ZONE and (whole_map or (target == "self" and centre)):
        tried("self")
    if "A" in sides and (whole_map or (target == "enemy" and centre) or (target == "self" and around)):
        tried("enemy")
    if not sure and target == "enemy" and effect.get("sides_follow_the_caster"):
        out = {fighter: (failed or "whose", blocked) for fighter, (failed, blocked) in out.items()}
    if out:
        return out
    if "A" in sides:
        return {"none": ("enemy", frozenset())}
    if sides and not sides & SUMMON_LETTERS:
        return {"none": ("ally", frozenset())}
    return {"none": ("summon" if sides else "condition", frozenset())}


def _may_reach_the_caster(effect: Mapping[str, Any]) -> bool:
    """Whether a zone put on somebody else can take in a caster its letters name."""
    zone = effect.get("zone") or {}
    return bool(set(_tokens(effect.get("target_mask"))) & CASTER_IN_THE_ZONE
                and _shape_of(zone) != "P" and (zone.get("param1") or 0) > 0)


def _timing(effect: Mapping[str, Any]) -> Optional[str]:
    codes = {code for code in str(effect.get("triggers") or "").split("|") if code}
    if "I" not in codes:
        return "later" if codes and codes <= LATER_TRIGGERS else "trigger"
    if effect.get("delay"):
        return "later"
    return "random" if effect.get("random") else None


SHOWN_ONLY = "shown"
NEXT_HIT = "next_hit"
NOBODY = {"self": frozenset(), "enemy": frozenset()}
STATE_TEST = re.compile(r"^\*?[eE]\d+$")
SUMMON_TEST = re.compile(r"^F\d+$")
BREED_TEST = re.compile(r",b(\d+)")
_WORST_FIRST = ("later", "random", "trigger", "condition", "counter", "life", "summon", "ally",
                "enemy", "state", "whose", NEXT_HIT, STEAL)


def while_hurt(effect: Mapping[str, Any], kind: Optional[str]) -> Mapping[str, Any]:
    """A heal's row without the test that HP is under 100%, which holds whenever there is HP to restore."""
    if kind not in ("heal", "heal_percent_max_hp"):
        return effect
    tokens = _tokens(effect.get("target_mask"))
    kept = [token for token in tokens
            if not (WHILE_HURT.match(token) and int(WHILE_HURT.match(token).group(1)) >= 100)]
    return effect if kept == tokens else dict(effect, target_mask=",".join(kept))


def gone_at_the_next_hit(level, key, number, target, sure) -> bool:
    """Whether a row of this level takes the caster's shield off at the first hit it suffers: 2945, or 406 naming the level's own spell, on D alone."""
    for effect in level.get(key) or []:
        codes = set(str(effect.get("triggers") or "").split("|"))
        if ("D" in codes and "I" not in codes and not gds._client_only(effect)
                and (effect.get("effect_id") == REMOVES_AN_EFFECT
                     or effect.get("effect_id") == REMOVES_A_SPELL and effect.get("value") == number)):
            bare = dict(effect, target_mask=",".join(
                token for token in _tokens(effect.get("target_mask")) if not STATE_TEST.match(token)))
            if lands(bare, target, NOBODY, sure).get("self", ("", ()))[0] is None:
                return True
    return False


def row_of(effect, kind, wording, level) -> Dict[str, Any]:
    """The generated row of one heal, shield, steal or lasting defence."""
    dice = effect.get("dice") or {}
    low = dice.get("min") or 0
    row = {"kind": kind, "effect_id": effect.get("effect_id"), "min": low,
           "max": dice.get("max") or low}
    if kind == "spell_base_heals":
        row.update(min=effect.get("value") or 0, max=effect.get("value") or 0, spell_id=low)
    if kind in ("heal", STEAL):
        row["element"] = next(value for word, value in _ELEMENTS.items() if word in wording)
    if kind in ("resist_percent", "resist_kind"):
        named = NAMED_RESISTANCE.search(wording)
        row["against"] = _ELEMENTS.get(named.group(1), named.group(1)) if named else "all"
    worn_by = HIT_IN.get(effect.get("triggers")) if kind == "resist_percent_lost" else None
    if worn_by and (level.get("max_stack") or 0) > 0:
        named = NAMED_RESISTANCE.search(wording)
        row.update(against=_ELEMENTS.get(named.group(1)) if named else "all", worn_by=worn_by,
                   stack=level["max_stack"])
    if effect.get("duration"):
        row["duration"] = effect["duration"]
    if level.get("max_stack") and level["max_stack"] > 0 and kind.startswith("shield"):
        row["stack"] = level["max_stack"]
    return row


def base_heals_of(number) -> str:
    """The stat that raises the rolls of this spell's heals alone."""
    return "base_heals_%s" % number


def boost_of(effect, stat, level, source) -> Dict[str, Any]:
    """The generated boost of one row raising the AP, or a stat a heal, a steal or a critical reads."""
    dice = effect.get("dice") or {}
    low = dice.get("min") or 0
    boost = {"stat": stat, "min": low, "max": dice.get("max") or low, "by": source}
    if stat.startswith("base_heals"):
        boost.update(min=effect.get("value") or 0, max=effect.get("value") or 0)
    if (level.get("max_stack") or 0) > 0:
        boost["stack"] = level["max_stack"]
    return boost


def child_of(effect, wording, spells, seen, missing=None):
    """([(level, spell id)] a row runs, why their rows wait)."""
    effect_id = effect.get("effect_id")
    placed = effect_id in gds.PLACED_BY_EFFECT
    if not placed and wording != "#1" or effect_id == gds.BOMB_EFFECT_ID:
        return [], None
    dice = effect.get("dice") or {}
    child_id, grade = dice.get("min"), dice.get("max")
    child = spells.get(child_id)
    if child is None:
        if not placed and child_id and missing is not None:
            missing.add(child_id)
        return [], None
    if (child_id, grade) in seen or len(seen) > MAX_DEPTH:
        return [], None
    return ([(level, child_id) for level in child.get("levels") or [] if level.get("grade") == grade],
            ("later" if effect_id in LATER_PLACED else "trigger") if placed else None)


def _keeps_the_caster(effect, target, fighter):
    """Whether the C of the spell this row runs is still the caster of the first one."""
    return (fighter == "self" or "enemy" not in (target, fighter)
            or effect.get("keeps_the_caster") or effect.get("effect_id") in KEEPS_THE_CASTER)


def _names_a_summon(effect) -> bool:
    """Whether a mask names the summons it lands on, which no character is, and not the caster beside them."""
    tokens = _tokens(effect.get("target_mask"))
    return "C" not in tokens and any(SUMMON_TEST.match(token) for token in tokens)


class Walk(object):
    """One cast of a spell level followed through every spell it runs, for one aim and the states held."""

    def __init__(self, spells, kinds, spell, level, aim, states=(), marks=(), breed=None, sources=None):
        self.spells = spells
        self.kinds = kinds
        self.sources = sources or Sources(spells, kinds, [spell])
        self.aim = aim
        self.held = {"self": set(states), "enemy": set(marks)}
        self.breed = breed
        self.rows: List[Dict[str, Any]] = []
        self.missing: Set[int] = set()
        self.cast = (spell.get("ankama_id"), level.get("grade"))
        self.shown_at_a_grade = {
            self._amount(effect) for grade in spell.get("levels") or () for effect in grade["effects"]
            if gds._client_only(effect) or self._of_another_breed(effect)}

    def run(self, level, key):
        cards = self._cards(level, key)
        self.cards = Counter(cards)
        self._visit(level, key, self.aim, None, frozenset(), True,
                    frozenset((self.cast,)), cards, self.cast[0], False)
        if len(cards) == 1:
            self._land_what_the_card_shows(*cards.popitem())
        landed = {(row["effect_id"], row["min"]) for row in self.rows}
        for effect in level.get(key) or []:
            kind = self.kinds.get(wording_of(effect))
            if kind and gds._client_only(effect) and self._amount(effect) not in landed:
                self._keep(effect, kind, wording_of(effect), level, "self", SHOWN_ONLY, frozenset())
        for row in self.rows:
            row.pop("blocked", None)
            if row.get("apart") or not row["kind"].startswith("shield") or not (
                    row.get("stack") or row["by"] in self.sources.strippable):
                row.pop("by", None)
        return self

    def _land_what_the_card_shows(self, amount, times):
        """Lands the one heal or shield the card shows with no condition, when only states of the caster hold its row back and every row so held is the card's at some grade."""
        rows = [row for row in self.rows if (row["effect_id"], row["min"]) == amount]
        times -= sum(1 for row in rows if row.get("apart") in (None, "ally"))
        if any(row.get("apart") == "state" and row["kind"] in TURN_KINDS
               and (row["effect_id"], row["min"]) not in self.shown_at_a_grade for row in self.rows):
            return
        for row in rows:
            if (times > 0 and row.get("apart") == "state"
                    and all(who == "self" and state > 0 for who, state in row["blocked"])):
                times -= 1
                del row["apart"]
                row["by_card"] = sorted(state for _who, state in row["blocked"])

    @staticmethod
    def _amount(effect):
        return effect.get("effect_id"), (effect.get("dice") or {}).get("min") or 0

    def _of_another_breed(self, effect):
        """Whether a row asks of the caster a breed it never is: the card shows it, no cast lands it."""
        asked = BREED_TEST.findall(effect.get("target_mask") or "")
        return bool(self.breed and asked) and str(self.breed) not in asked

    def _cards(self, level, key) -> Counter:
        """How often the client's own card shows each heal or shield landing on the caster at once."""
        cards: Counter = Counter()
        for effect in level.get(key) or []:
            if (self.kinds.get(wording_of(effect)) in TURN_KINDS and _timing(effect) is None
                    and (gds._client_only(effect) or self._of_another_breed(effect))):
                bare = while_hurt(dict(effect, target_mask=BREED_TEST.sub("", effect["target_mask"])),
                                  self.kinds.get(wording_of(effect)))
                if lands(bare, self.aim, self.held, True).get("self", ("", ()))[0] is None:
                    cards[self._amount(effect)] += 1
        return cards

    def _visit(self, level, key, target, carried, barred, sure, seen, cards, source, by_a_summon):
        # A level's rows all read the states standing when it starts: Rage 13745 climbs one step a cast
        before = {fighter: set(states) for fighter, states in self.held.items()}
        brief = gone_at_the_next_hit(level, key, source, target, sure)
        for effect in level.get(key) or []:
            if gds._client_only(effect):
                continue
            timing = _timing(effect)
            wording = wording_of(effect)
            side, kind = classify(effect, self.kinds, self.spells)
            if side != DEFENSIVE:
                kind = STEAL if side == DAMAGE and STEAL_WORDING.search(wording) else None
            landed = lands(while_hurt(effect, kind), target, before, sure)
            on_a_summon = _names_a_summon(effect) or by_a_summon and "C" in _tokens(effect.get("target_mask"))
            # What a steal takes goes to whoever casts it
            for_a_summon = by_a_summon if kind == STEAL else on_a_summon
            for fighter, (failed, blocked) in landed.items():
                if failed == "whose" and kind and cards[self._amount(effect)] > 0:
                    failed = None
                wears_off = NEXT_HIT if brief and fighter == "self" and kind in TURN_KINDS and (
                    kind.startswith("shield")) else None
                reasons = [reason for reason in (carried, timing, failed, wears_off) if reason]
                why = min(reasons, key=_WORST_FIRST.index, default=None)
                blocked = blocked | barred
                if kind == STEAL:
                    if fighter != "self":
                        self._keep(effect, kind, wording, level, fighter,
                                   "summon" if for_a_summon else why or STEAL, blocked)
                elif kind:
                    self._keep(effect, kind, wording, level, fighter,
                               "summon" if for_a_summon else why, blocked, source)
                if why is None and fighter != "none" and not on_a_summon:
                    self._remember(effect, fighter)
                self._follow(effect, wording, target if fighter == "none" else fighter, why, blocked,
                             sure and _keeps_the_caster(effect, target, fighter), seen, cards,
                             on_a_summon if effect.get("effect_id") in CAST_BY_THE_TARGET else by_a_summon)

    def _strip(self, number, fighter):
        """Effect 406: the states and shields that spell put on the fighter go."""
        self.held[fighter] -= self.sources.states_of(number)
        if fighter == "self" and number in self.sources.strippable:
            self.rows = [row for row in self.rows
                         if row.get("apart") or row["kind"] not in TURN_KINDS
                         or not row["kind"].startswith("shield") or row["by"] != number]

    def _remember(self, effect, fighter):
        state = effect.get("value")
        if effect.get("effect_id") == GIVES_STATE and state:
            self.held[fighter].add(state)
        elif effect.get("effect_id") == REMOVES_A_SPELL:
            self._strip(state, fighter)
        elif effect.get("effect_id") == REMOVES_STATE:
            self.held[fighter].discard(state)

    def _follow(self, effect, wording, fighter, why, blocked, sure, seen, cards, by_a_summon):
        # The rows hanging on a state nothing makes sure are not listed
        if why and effect.get("added"):
            return
        runs, why_not = child_of(effect, wording, self.spells, seen, self.missing)
        for level, child in runs:
            self._visit(level, "effects", fighter, why or why_not, blocked, sure,
                        seen | {(child, level.get("grade"))}, cards, child, by_a_summon)

    def _keep(self, effect, kind, wording, level, fighter, why, blocked, source=None):
        row = row_of(effect, kind, wording, level)
        if why is None and fighter != "self":
            why = "enemy"
        if why:
            row["apart"] = why
        row["blocked"] = blocked
        row["by"] = source
        self.rows.append(row)


def _merged(rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Counted rows as they land, the others once each with how often they come."""
    out: List[Dict[str, Any]] = []
    apart: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if not row.get("apart"):
            out.append(dict(row))
            continue
        key = json.dumps(row, sort_keys=True)
        if key in apart:
            apart[key]["times"] = apart[key].get("times", 1) + 1
        else:
            apart[key] = dict(row)
    return out + list(apart.values())


def _aims(level: Mapping[str, Any]) -> List[str]:
    reach = level.get("range") or {}
    out = []
    if not reach.get("min"):
        out.append("self")
    if reach.get("max"):
        out.append("enemy")
    return out


def _both(left, right):
    return [(a[0] | b[0], a[1] | b[1]) for a in left for b in right]


def criterion_states(criterion: Any) -> Optional[List[Tuple[FrozenSet[int], FrozenSet[int]]]]:
    """[(needed states, forbidden states)], any one of which opens a level's criterion, None when a part is no state test."""
    tokens = CRITERION_TOKENS.findall(str(criterion or "").replace(" ", ""))
    if not tokens:
        return [(frozenset(), frozenset())]

    def any_of(place):
        out, place = all_of(place)
        while tokens[place:place + 1] == ["|"]:
            found, place = all_of(place + 1)
            out = out + found
        return out, place

    def all_of(place):
        out, place = one(place)
        while tokens[place:place + 1] == ["&"]:
            found, place = one(place + 1)
            out = _both(out, found)
        return out, place

    def one(place):
        token = tokens[place]
        if token == "(":
            out, place = any_of(place + 1)
            if tokens[place] != ")":
                raise ValueError(criterion)
            return out, place + 1
        match = CRITERION_STATE.match(token)
        if not match:
            raise ValueError(criterion)
        state = frozenset((int(match.group(2)),))
        return [(state, frozenset()) if match.group(1) == "=" else (frozenset(), state)], place + 1

    try:
        out, place = any_of(0)
    except (ValueError, IndexError):
        return None
    if place != len(tokens):
        return None
    return [(needs, forbids) for needs, forbids in out if not needs & forbids]


class Cast(object):
    """What one spell level lands at one aim, whatever the states standing."""

    def __init__(self, spells, kinds, spell, level, aim, breed=None, sources=None):
        self.start = (spells, kinds, spell, level, aim)
        self.breed = breed
        self.sources = sources or Sources(spells, kinds, [spell])
        self.level = level
        self.opens = criterion_states(level.get("states_criterion"))
        self.walks: Dict[Any, Any] = {}

    def at(self, states=frozenset(), marks=frozenset()):
        """{face: (rows, walk)} with these states on the caster and these marks on the enemy."""
        key = (frozenset(states), frozenset(marks))
        if key not in self.walks:
            faces = self.walks[key] = {}
            for name, effects in (("normal", "effects"), ("critical", "critical_effects")):
                if name == "critical" and not (self.level.get("critical_hit_probability")
                                               and self.level.get(effects)):
                    continue
                spells, kinds, spell, level, aim = self.start
                walk = Walk(spells, kinds, spell, level, aim, *key, breed=self.breed,
                            sources=self.sources).run(level, effects)
                rows = _merged(walk.rows)
                if self.opens is None:
                    rows = [dict(row, apart=row.get("apart") or "condition") for row in rows]
                faces[name] = (rows, walk)
        return self.walks[key]


def stats_read(casts: Sequence[Cast]) -> Set[str]:
    """The stats a heal, a steal or a critical of these casts reads."""
    stats: Set[str] = set()
    for cast in casts:
        for rows, _walk in cast.at().values():
            for row in rows:
                if row["kind"] in ("heal", STEAL):
                    stats |= {"finalheals", "heals"} | set(
                        ELEMENT_STATS.values() if row["element"] == "best" else (ELEMENT_STATS[row["element"]],))
                if row["kind"] == STEAL:
                    stats |= {"pow", "dam", "final"}
                if row["kind"] in TURN_KINDS | {STEAL} and "critical" in cast.at():
                    stats.add("ch")
    return stats


def _none_holds(groups: Sequence[Sequence[int]]) -> List[FrozenSet[int]]:
    """The signed states of which one set stands exactly when no group of states stands whole."""
    ways: List[FrozenSet[int]] = [frozenset()]
    for group in groups:
        ways = [way | set(group[:place]) | {-state} for way in ways for place, state in enumerate(group)
                if state not in way and not any(-before in way for before in group[:place])]
    return ways


ROW, RAISE, AP, STRIP, GIVE, TAKE, RUN, LOCK = "row", "raise", "ap", "strip", "give", "take", "run", "lock"


class Scripts(object):
    """What the casts of a class land and move now, each row with the states it asks of the caster and of the enemy."""

    def __init__(self, spells, kinds, sources, stats):
        self.spells = spells
        self.kinds = kinds
        self.sources = sources
        self.stats = stats
        self.parts: List[List[Tuple[FrozenSet[int], FrozenSet[int], str, Any]]] = []

    def of(self, cast, face):
        """The part a cast starts with, for its normal or its critical rows."""
        _spells, _kinds, spell, level, aim = cast.start
        rows, walk = cast.at()[face]
        cast_id = (spell.get("ankama_id"), level.get("grade"))
        part = self._part(level, "critical_effects" if face == "critical" else "effects", aim, True,
                          frozenset((cast_id,)), walk.cards, cast_id[0])
        for row in rows:
            if row.get("by_card"):
                if len(row["by_card"]) != 1:
                    raise SystemExit("spell %s: the card stands for %s" % (cast_id[0], row["by_card"]))
                asking = [(path, like) for path, like in self._rows_asking(part)
                          if (like["effect_id"], like["min"]) == (row["effect_id"], row["min"])]
                held_back = {tuple(sorted(path)) for path, _like in asking}
                row = dict(row, **{"base": like["base"] for _path, like in asking if "base" in like})
                for mine in _none_holds(sorted(held_back)):
                    self.parts[part].append((mine, frozenset(), ROW, row))
        return part

    def _part(self, level, key, target, sure, seen, cards, source):
        ops: List[Tuple[FrozenSet[int], FrozenSet[int], str, Any]] = []
        brief = gone_at_the_next_hit(level, key, source, target, sure)
        for place, effect in enumerate(level.get(key) or []):
            if gds._client_only(effect) or _timing(effect):
                continue
            kind = self.kinds.get(wording_of(effect))
            effect = while_hurt(effect, kind)
            tokens = _tokens(effect.get("target_mask"))
            tests = [token for token in tokens if STATE_TEST.match(token)]
            bare = dict(effect, target_mask=",".join(token for token in tokens if token not in tests))
            landed = lands(bare, target, NOBODY, sure)
            if effect.get("effect_id") == LOSES_AP and _may_reach_the_caster(bare):
                landed["self"] = landed.get("self", (None, frozenset()))
            for fighter, (failed, _blocked) in landed.items():
                if brief and fighter == "self" and kind in TURN_KINDS and kind.startswith("shield"):
                    continue
                self._ops_of(ops, effect, place, tests, fighter, failed, level, target, sure, seen, cards,
                             source)
        self.parts.append(ops)
        return len(self.parts) - 1

    def _ops_of(self, ops, effect, place, tests, fighter, failed, level, target, sure, seen, cards, source):
        wording = wording_of(effect)
        side, kind = classify(effect, self.kinds, self.spells)
        if side != DEFENSIVE:
            kind = STEAL if side == DAMAGE and STEAL_WORDING.search(wording) else None
        if failed == "whose" and kind and cards[Walk._amount(effect)] > 0:
            failed = None
        if failed:
            return
        asked: Dict[str, Set[int]] = {"self": set(), "enemy": set()}
        for token in tests:
            number = int(token.lstrip("*")[1:])
            asked["self" if token.startswith("*") else fighter].add(
                number if token.lstrip("*")[0] == "E" else -number)
        if any(-number in states for states in asked.values() for number in states):
            return
        effect_id, state = effect.get("effect_id"), effect.get("value")

        def add(*op):
            ops.append((frozenset(asked["self"]), frozenset(asked["enemy"])) + op)

        if kind == STEAL and fighter != "self" or kind in TURN_KINDS and fighter == "self":
            row = row_of(effect, kind, wording, level)
            if kind == "heal" and source in self.sources.raised:
                row["base"] = base_heals_of(source)
            if kind == STEAL:
                row["apart"] = STEAL
            elif kind.startswith("shield"):
                if row.get("stack") or source in self.sources.strippable:
                    row["by"] = source
                if row.get("stack"):
                    row["place"] = place
            add(ROW, row)
        stat = raised_stat(effect, kind)
        if stat in self.stats and (fighter == "enemy") == ("steals" in wording):
            add(RAISE, dict(boost_of(effect, stat, level, source), place=place))
        if kind == "spell_base_heals" and fighter == "self":
            add(RAISE, dict(boost_of(effect, base_heals_of(effect["dice"]["min"]), level, source), place=place))
        if effect_id in GIVES_AP and fighter == "self":
            gain = boost_of(effect, "ap", level, source)
            if gain["min"] != gain["max"]:
                raise SystemExit("spell %s gives back %s to %s AP" % (source, gain["min"], gain["max"]))
            if effect.get("duration") and ("stack" in gain or source in self.sources.strippable):
                add(RAISE, dict(gain, place=place))
            else:
                add(AP, gain["min"])
        elif effect_id == LOSES_AP and fighter == "self":
            add(AP, -((effect.get("dice") or {}).get("min") or 0))
        if effect_id == SETS_A_COOLDOWN and (state or 0) > 0 and fighter == "self":
            add(LOCK, effect["dice"]["min"])
        if effect_id == GIVES_STATE and state:
            add(GIVE, (fighter, state, effect.get("duration") or 0))
        elif effect_id == REMOVES_STATE:
            add(TAKE, (fighter, (state,)))
        elif effect_id == REMOVES_A_SPELL:
            if fighter == "self" and state in self.sources.strippable:
                add(STRIP, state)
            only = self.sources.states_of(state)
            if only:
                add(TAKE, (fighter, tuple(sorted(only))))
        runs, why_not = child_of(effect, wording, self.spells, seen)
        if why_not:
            return
        sure = sure and _keeps_the_caster(effect, target, fighter)
        for child, number in runs:
            add(RUN, self._part(child, "effects", fighter, sure, seen | {(number, child.get("grade"))}, cards,
                                number))

    def one_at_a_time(self) -> List[List[int]]:
        """The groups of caster states of which no more than one ever stands: each part that moves them leaves at most one."""
        def own_moves(part, group):
            return [found for found in self.parts[part] if found[2] in (GIVE, TAKE) and found[3][0] == "self"
                    and group & set((found[3][1],) if found[2] == GIVE else found[3][1])]

        def alone(part, group):
            moves = own_moves(part, group)
            if moves and any(own_moves(arg, group) for _mine, _theirs, op, arg in self._ops_run(part) if op == RUN):
                return False
            for start in [set()] + [{state} for state in group]:
                held = set(start)
                for mine, theirs, op, arg in moves:
                    asked = {state for state in mine if abs(state) in group}
                    if any((abs(state) in start) != (state > 0) for state in asked):
                        continue
                    if op == GIVE:
                        held.add(arg[1])
                    elif asked == set(mine) and not theirs:
                        held -= set(arg[1])
                if len(held) > 1:
                    return False
            return True

        groups = {frozenset(arg[1] for _mine, _theirs, op, arg in part if op == GIVE and arg[0] == "self")
                  for part in self.parts}
        return sorted(sorted(group) for group in groups if len(group) > 1
                      and all(alone(part, group) for part in range(len(self.parts))))

    def moved(self, kind):
        """{(fighter, state)} some part gives, or takes."""
        return {(arg[0], state) for part in self.parts for _mine, _theirs, op, arg in part if op == kind
                for state in ((arg[1],) if op == GIVE else arg[1])}

    def _ops_run(self, part):
        for found in self.parts[part]:
            yield found
            if found[2] == RUN:
                yield from self._ops_run(found[3])

    def drop_whole_hands(self, first: Sequence[int]) -> Set[int]:
        """Leaves out the runs of a cast that can put more than MOST_STATES_PUT of the states the rows ask for, and gives the first parts of such casts."""
        rows = {state for part in first for path, _row in self._rows_asking(part) for state in path}
        dropped, left_out = set(), set()
        for part in first:
            put = [found for found in self._ops_run(part) if found[2] == GIVE and found[3][0] == "self"
                   and found[3][1] in rows]
            if len({found[3][1] for found in put}) > MOST_STATES_PUT:
                dropped.add(part)
                dealt = {id(found) for found in put}
                left_out |= {id(found) for found in self._ops_run(part) if found[2] == RUN
                             and any(id(other) in dealt for other in self._ops_run(found[3]))} | dealt
        self.parts = [[found for found in part if id(found) not in left_out] for part in self.parts]
        return dropped

    def _rows_asking(self, part, path=frozenset()):
        """(the caster states asked on the way, row) of each row this part leads to."""
        for mine, _theirs, op, arg in self.parts[part]:
            asked = path | {state for state in mine if state > 0}
            if op == ROW:
                yield asked, arg
            elif op == RUN:
                yield from self._rows_asking(arg, asked)

    def _reached(self, casts, stands, most=None):
        """({(fighter, state)} these casts put from these ones, {id(op)} they land), within so many casts, no state ever in the way."""
        landed: Set[int] = set()

        def opened(opens):
            return any(all(("self", state) in stands for state in needs) for needs, _forbids in opens or ())

        def play(part, held):
            before = set(held)
            for found in self.parts[part]:
                mine, theirs, op, arg = found
                asked = {("self", state) for state in mine} | {("enemy", state) for state in theirs}
                if any(state > 0 and (who, state) not in before for who, state in asked):
                    continue
                landed.add(id(found))
                if op == RUN:
                    play(arg, held)
                elif op == GIVE:
                    held.add(arg[:2])

        for _cast in range(most) if most else itertools.count():
            after = set(stands)
            for opens, parts in casts:
                for part in parts if opened(opens) else ():
                    held = set(stands)
                    play(part, held)
                    after |= held
            if not most and after == stands:
                break
            stands = after
        return stands, landed

    def begun_in(self, casts) -> Set[int]:
        """The caster states a cast needs and no cast puts from nothing: the fight itself gives them."""
        stands, _landed = self._reached(casts, set())
        return {state for opens, _parts in casts for needs, _forbids in opens or ()
                for state in needs if ("self", state) not in stands}

    def boosts_reached(self, casts) -> Set[int]:
        """The spells whose boosts some order of casts lands, however long."""
        _stands, landed = self._reached(casts, {("self", state) for state in self.begun_in(casts)})
        return {found[3]["by"] for part in self.parts for found in part
                if found[2] == RAISE and id(found) in landed}

    def drop_late_steps(self, casts: Sequence[Tuple[Optional[List[Any]], List[int]]]) -> Set[int]:
        """Leaves out the moves, the boosts and the AP no turn reaches within MOST_CASTS_FOLLOWED casts, and gives the first parts of the casts that lose a step a longer turn reaches."""
        begun = {("self", state) for state in self.begun_in(casts)}
        _stands, landed = self._reached(casts, begun, MOST_CASTS_FOLLOWED)
        late = self._reached(casts, begun)[1] - landed
        short = {part for _opens, parts in casts for part in parts
                 if any(id(found) in late and found[2] != ROW for found in self._ops_run(part))}
        self.parts = [[found for found in part if found[2] == ROW or id(found) in landed] for part in self.parts]
        return short

    def trim(self, assumable: Set[int], always: Set[int]):
        """Drops what asks for a state nothing can give, then every move of a state no row that counts hangs on."""
        while True:
            stands = self.moved(GIVE) | {("self", state) for state in assumable}
            before = sum(map(len, self.parts))
            self.parts = [[(frozenset(state for state in mine if ("self", abs(state)) in stands),
                            frozenset(state for state in theirs if ("enemy", abs(state)) in stands), op, arg)
                           for mine, theirs, op, arg in part
                           if all(state < 0 or ("self", state) in stands for state in mine)
                           and all(state < 0 or ("enemy", state) in stands for state in theirs)]
                          for part in self.parts]
            if sum(map(len, self.parts)) == before:
                break
        matter = {("self", state) for state in always} & (self.moved(GIVE)
                                                          | {("self", state) for state in assumable})
        live: Set[int] = set()

        def counts(op, arg):
            if op in (GIVE, TAKE):
                return any((arg[0], state) in matter for state in ((arg[1],) if op == GIVE else arg[1]))
            return op != RUN or arg in live

        while True:
            size = len(matter), len(live)
            for number, part in enumerate(self.parts):
                for mine, theirs, op, arg in part:
                    if counts(op, arg):
                        live.add(number)
                        matter |= {("self", abs(state)) for state in mine}
                        matter |= {("enemy", abs(state)) for state in theirs}
            if size == (len(matter), len(live)):
                break
        self.parts = [[(mine, theirs, op, arg if op != TAKE else
                        (arg[0], tuple(state for state in arg[1] if (arg[0], state) in matter)))
                       for mine, theirs, op, arg in part if counts(op, arg)] for part in self.parts]
        return matter

    def boosts_kept(self, first: Sequence[int]) -> Set[int]:
        """The spells whose boosts these parts still lead to."""
        return {arg["by"] for part in first for _mine, _theirs, op, arg in self._ops_run(part) if op == RAISE}

    def rows_of(self, part):
        """Every row this part can land, whatever stands."""
        for _mine, _theirs, op, arg in self.parts[part]:
            if op == ROW:
                yield arg
            elif op == RUN:
                yield from self.rows_of(arg)

    def written(self, first: Sequence[int]):
        """({part: its place}, the parts these lead to as the files keep them, the same ones written once)."""
        places: Dict[int, int] = {}
        found: Dict[str, int] = {}
        out: List[List[Any]] = []

        def place(number):
            if number not in places:
                ops = [[sorted(mine), sorted(theirs), op, place(arg) if op == RUN else arg]
                       for mine, theirs, op, arg in self.parts[number]]
                text = json.dumps(ops, sort_keys=True)
                if text not in found:
                    found[text] = len(out)
                    out.append(ops)
                places[number] = found[text]
            return places[number]

        for number in first:
            place(number)
        return places, out


def left_aside(spells, kinds, sources, stats, cast) -> Tuple[Set[Any], Set[Any]]:
    """What a cast can land or move by a random draw, then on a test no state answers: ROW, RAISE, AP or a state."""
    _spells, _kinds, spell, level, _aim = cast.start
    by_chance: Set[Any] = set()
    on_condition: Set[Any] = set()
    opened_by: Set[int] = set()
    waiting = [(level, spell.get("ankama_id"), key, False, False) for key in ("effects", "critical_effects")]
    read = set()
    while waiting:
        level, number, key, chance, condition = waiting.pop()
        if (number, level.get("grade"), key, chance, condition) in read:
            continue
        read.add((number, level.get("grade"), key, chance, condition))
        for effect in level.get(key) or []:
            timing = _timing(effect)
            tokens = _tokens(effect.get("target_mask"))
            tests = {_test_fails(token, "self", NOBODY, set()) for token in tokens
                     if token not in SIDE_LETTERS and not STATE_TEST.match(token)}
            if (gds._client_only(effect) or timing not in (None, "random")
                    or any(BREED_TEST.match("," + token) for token in tokens)):
                continue
            drawn, asked = chance or timing == "random", condition or bool(tests - {None})
            wording, effect_id = wording_of(effect), effect.get("effect_id")
            kind = kinds.get(wording)
            found: Set[Any] = set()
            if set(tokens) & {"a", "c", "C"} and "summon" not in tests:
                if kind in TURN_KINDS:
                    found.add(ROW)
                if raised_stat(effect, kind) in stats or kind == "spell_base_heals":
                    found.add(RAISE)
                if effect_id in GIVES_AP:
                    found.add(AP)
                    opened_by |= {int(token.lstrip("*")[1:]) for token in tokens
                                  if STATE_TEST.match(token) and "E" in token}
            if effect_id in (GIVES_STATE, REMOVES_STATE):
                found.add(effect.get("value"))
            elif effect_id == REMOVES_A_SPELL:
                found |= sources.states_of(effect.get("value"))
            if drawn:
                by_chance |= found
            if asked:
                on_condition |= found
            runs, why_not = child_of(effect, wording, spells, ())
            waiting += [(child, child_id, "effects", drawn, asked) for child, child_id in runs if not why_not]
    return by_chance, on_condition | ({AP} if opened_by & on_condition else set())


def first_grade_when_one_level_opens_them(levels: Sequence[Mapping[str, Any]]
                                          ) -> Sequence[Mapping[str, Any]]:
    """The grades a build can pick, the ones one level opens together being the fight's, as the damage tables keep them."""
    return levels[:1] if len({level.get("min_player_level") for level in levels}) == 1 else levels


def counted(rows: Sequence[Mapping[str, Any]]) -> List[Mapping[str, Any]]:
    return [row for row in rows if not row.get("apart") and row["kind"] in TURN_KINDS]


def shown_on_the_caster(level: Mapping[str, Any], kinds: Mapping[str, str]) -> bool:
    """Whether the client's own card shows a heal or shield landing on the caster at once, with no test."""
    reach = level.get("range") or {}
    for effect in level.get("effects") or []:
        tokens = set(_tokens(effect.get("target_mask")))
        if (kinds.get(wording_of(effect)) in TURN_KINDS and _timing(effect) is None
                and tokens <= SIDE_LETTERS
                and ("C" in tokens or (tokens & CASTER_IN_THE_ZONE and not reach.get("min")))):
            return True
    return False


def named_states(names: Mapping[int, str], states: Set[int]) -> Dict[str, str]:
    """The states a page can name: the client marks its internal ones [!]."""
    return {str(state): names[state] for state in sorted(states)
            if state in names and not INTERNAL_NAME.match(names[state])}


def build(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]],
          game_version: str, tag: str, incurable: FrozenSet[int],
          state_names: Mapping[int, str]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(generated rows, report) of one version."""
    if not state_names:
        raise SystemExit("%s: no state has a name" % tag)
    empty = [name for name in class_data if name in gds.CHARACTER_CLASSES and (
        not class_data[name].get("spells")
        or not all(spell.get("levels") for spell in class_data[name]["spells"]))]
    if empty:
        raise SystemExit("%s: no spell, or one without a level, for %s" % (tag, ", ".join(sorted(empty))))
    spells = gds._build_spell_lookup(all_spells)
    kinds = kinds_by_wording(game_version)
    check_wordings(game_version, {wording_of(effect) for spell in all_spells
                                  for level in spell.get("levels") or []
                                  for key in ("effects", "critical_effects")
                                  for effect in level.get(key) or []})
    counts: Counter = Counter()
    classified: Dict[str, Counter] = {DAMAGE: Counter(), DEFENSIVE: Counter(),
                                      UNCLASSIFIED: Counter()}
    unread: Dict[Tuple[Any, str, str], Counter] = {}
    apart: Counter = Counter()
    missing: Set[int] = set()
    unmatched: List[str] = []
    classes: Dict[str, List[Dict[str, Any]]] = {}
    stopping: Set[int] = set()
    named: Set[int] = set()
    cut: Dict[str, Dict[str, List[List[Any]]]] = {}
    for class_name in filter(class_data.__contains__, gds.CHARACTER_CLASSES):
        breed = class_data[class_name].get("breed_id")
        read = []
        sources = Sources(spells, kinds, class_data[class_name]["spells"])
        for spell in sorted(class_data[class_name]["spells"], key=gds._sort_key):
            counts["spells"] += 1
            levels = spell.get("levels") or []
            for level in levels:
                for key in ("effects", "critical_effects"):
                    for effect in level.get(key) or []:
                        if effect.get("added"):
                            continue
                        side, reason = classify(effect, kinds, spells)
                        counts["rows"] += 1
                        classified[side][reason] += 1
                        if side == UNCLASSIFIED:
                            text = wording_of(effect)
                            unread.setdefault((effect.get("effect_id"), text, reason),
                                              Counter())[class_name] += 1
            casting = gds._casting(spell, len(levels), spells)
            levels = first_grade_when_one_level_opens_them(levels)
            read.append((spell, levels, casting,
                         [{aim: Cast(spells, kinds, spell, level, aim, breed, sources) for aim in _aims(level)}
                          for level in levels]))
        casts = [cast for _spell, _levels, _casting, found in read
                 for by_aim in found for cast in by_aim.values()]
        for cast in casts:
            for _rows, walk in cast.at().values():
                missing |= walk.missing
        stats = stats_read(casts)
        scripts = Scripts(spells, kinds, sources, stats)
        first = {id(cast): {face: scripts.of(cast, face) for face in cast.at()} for cast in casts}
        roots = {id(cast): list(first[id(cast)].values()) for cast in casts}
        ways_in = [(cast.opens, roots[id(cast)]) for cast in casts]
        boosts = scripts.boosts_reached(ways_in)
        dealt = scripts.drop_whole_hands([part for parts in roots.values() for part in parts])
        begun = scripts.begun_in(ways_in)
        late = scripts.drop_late_steps(ways_in)
        hands, short = ({cast.start[2].get("ankama_id") for cast in casts if parts & set(roots[id(cast)])}
                        for parts in (dealt, late))
        tests = [test for cast in casts for test in cast.opens or ()
                 if any(scripts.parts[part] for part in first[id(cast)].values())]
        cards = {state for cast in casts for rows, _walk in cast.at().values()
                 for row in rows for state in row.get("by_card") or ()}
        assumable = cards.union(*(needs for needs, _forbids in tests))
        matter = scripts.trim(assumable, assumable.union(incurable, *(forbids for _needs, forbids in tests)))
        lost = {"boosts_out_of_reach": boosts - scripts.boosts_kept(
                    [part for parts in roots.values() for part in parts]),
                "casts_dealing_a_whole_hand": hands, "steps_past_the_casts_followed": short}
        if any(lost.values()):
            cut[class_name] = {why: sorted([number, gds.pick_name(spells[number])] for number in found)
                               for why, found in lost.items() if found}
        standing = {state for who, state in matter if who == "self"}
        stopping |= standing & incurable
        named |= standing
        groups = scripts.one_at_a_time()
        worth = {ROW, RAISE, AP} | {state for _who, state in matter}
        for spell, levels, casting, found in read:
            places, parts = scripts.written([part for by_aim in found for cast in by_aim.values()
                                             for part in first[id(cast)].values()])
            rows = [{aim: dict({face: rows for face, (rows, _walk) in cast.at(
                         cast.opens[0][0] if cast.opens else frozenset()).items()},
                               cast=[places[part] for part in first[id(cast)].values()])
                     for aim, cast in by_aim.items()
                     if any(scripts.parts[part] for part in first[id(cast)].values())
                     or any(rows for rows, _walk in cast.at().values())} for by_aim in found]
            criteria = [level.get("states_criterion") or "" for level in levels]
            left = [left_aside(spells, kinds, sources, stats, next(iter(by_aim.values()))) if by_aim
                    else (set(), set()) for by_aim in found]
            aside = {"by_chance": [bool(drawn & worth) for drawn, _asked in left],
                     "ap_on_condition": [AP in asked for _drawn, asked in left]}
            if not any(rows) and not any(criteria) and not any(map(any, aside.values())):
                continue
            for by_aim in rows[-1:]:
                kept = {json.dumps(row, sort_keys=True) for faces in by_aim.values()
                        for row in faces.get("normal") or []}
                apart.update(json.loads(row).get("apart") or (
                    "counted by the card" if json.loads(row).get("by_card") else "counted")
                    for row in kept)
            entry = {"spell_id": spell.get("ankama_id"), "name": gds.pick_name(spell),
                     "levels": [level.get("min_player_level") or 1 for level in levels],
                     "casting": casting and {key: found[:len(levels)]
                                             for key, found in casting.items()},
                     "rows": rows, "parts": parts}
            entry.update({why: levels_aside for why, levels_aside in aside.items() if any(levels_aside)})
            asked = {abs(state) for part in parts for mine, _theirs, _op, _arg in part for state in mine}
            if any(asked.issuperset(group) for group in groups):
                entry["one_of"] = [group for group in groups if asked.issuperset(group)]
            if any(criteria):
                entry["opens"] = [
                    None if opened is None else [[sorted(needs), sorted(forbids)]
                                                 for needs, forbids in opened]
                    for opened in map(criterion_states, criteria)]
                needed = begun & set().union(*(needs for opened in map(criterion_states, criteria)
                                                            for needs, _forbids in opened or ()))
                if needed:
                    entry["begins_in"] = sorted(needed)
                if None in entry["opens"]:
                    entry["criterion"] = criteria
            classes.setdefault(class_name, []).append(entry)
            if shown_on_the_caster(levels[-1], kinds) and not any(
                    counted(scripts.rows_of(first[id(cast)]["normal"])) for cast in found[-1].values()):
                unmatched.append({
                    "class": class_name, "spell_id": entry["spell_id"], "spell": entry["name"],
                    "reasons": sorted({row["apart"] for faces in rows[-1].values()
                                       for row in faces.get("normal") or []
                                       if row["kind"] in TURN_KINDS and row.get("apart")})})
    unknown = missing - ABSENT_SPELLS.get(game_version, frozenset())
    if unknown:
        raise SystemExit("%s: spells run and absent from the files: %s" % (tag, sorted(unknown)))
    generated = {"version": game_version, "tag": tag, "incurable_states": sorted(stopping),
                 "states": named_states(state_names, named),
                 "cut": cut, "classes": classes}
    report = {
        "version": game_version, "tag": tag, "spells": counts["spells"], "rows": counts["rows"],
        "classified": {side: sum(found.values()) for side, found in classified.items()},
        "defensive_kinds": dict(classified[DEFENSIVE].most_common()),
        "unclassified_reasons": dict(classified[UNCLASSIFIED].most_common()),
        "highest_level_rows": dict(apart.most_common()),
        "shown_on_the_caster_and_not_counted": unmatched,
        "steps_not_followed": cut,
        "spells_run_but_absent_from_the_files": sorted(missing),
        "unclassified": [
            {"effect_id": effect_id, "text": text, "reason": reason,
             "rows": sum(found.values()), "classes": sorted(found)}
            for (effect_id, text, reason), found in sorted(
                unread.items(), key=lambda item: (-sum(item[1].values()), item[0][0]))],
    }
    return generated, report


def _tag_of(game_version: str) -> str:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import fashionista_version
    return {"dofus3": fashionista_version.FASHIONISTA_VERSION,
            "beta": fashionista_version.FASHIONISTA_BETA_VERSION,
            "dofus2": fashionista_version.FASHIONISTA_DOFUS2_VERSION,
            "touch": fashionista_version.FASHIONISTA_TOUCH_VERSION,
            "touchbeta": fashionista_version.FASHIONISTA_TOUCHBETA_VERSION,
            "retro": fashionista_version.FASHIONISTA_RETRO_VERSION,
            "retrobeta": fashionista_version.FASHIONISTA_RETROBETA_VERSION}[game_version]


def incurable_states(data: Path, tag: str) -> FrozenSet[int]:
    """The states the client flags as stopping heals."""
    states = gds._load_datacenter_table(data / "raw" / tag / "spell_states.json")
    found = frozenset(state for state, record in states.items() if record.get("incurable"))
    if not found:
        raise SystemExit("%s: no state of spell_states.json is incurable" % tag)
    return found


def state_names(data: Path, tag: str) -> Dict[int, str]:
    """{state: its English name} of this version, the client's links and markup stripped."""
    texts = gds.load_json(data / "raw" / tag / "en.json")
    texts = texts.get("entries") or texts.get("texts") or texts
    out = {}
    for state, record in gds._load_datacenter_table(data / "raw" / tag / "spell_states.json").items():
        name = re.sub(r"\{[^{}]*::|\}|<[^>]*>", "", str(texts.get(str(record.get("nameId"))) or ""))
        if name.strip():
            out[state] = name.strip()
    return out


def _mark_client_only(all_spells, raw_levels) -> None:
    """The 2.73 rows the client only shows, and the zones its spells.json leaves out."""
    rows = [effect for level in raw_levels for key in ("effects", "criticalEffect")
            for effect in level.get(key) or []]
    gds.CLIENT_ONLY_EFFECTS = gds._client_only_effects(rows)
    zones = gds._raw_zones(rows)
    for spell in all_spells:
        for level in spell.get("levels") or []:
            for key in ("effects", "critical_effects"):
                for effect in level.get(key) or []:
                    raw = zones.get(effect.get("effect_uid"))
                    if raw and not (effect.get("zone") or {}).get("shape"):
                        sizes = [part for part in raw[1:].split(",") if part]
                        effect["zone"] = {"raw": raw, **{
                            name: int(sizes[place]) if len(sizes) > place and sizes[place].isdigit()
                            else 0 for place, name in enumerate(("param1", "param2"))}}


def read_touch(game_version: str, folder: Optional[Path], tag: Optional[str]
               ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    tables = touch_spell_rows.read_tables(game_version, folder)
    class_data, all_spells = touch_spell_rows.transformed(tables, plain_wording)
    gds.AP_COST_GROWS = {}
    gds.AP_GAIN_FROM_THE_CARD = {}
    gds.CLIENT_ONLY_EFFECTS = frozenset()
    used = {effect["effect_id"] for spell in all_spells for level in spell["levels"]
            for key in ("effects", "critical_effects") for effect in level[key]}
    touch_spell_rows.check_signs(tables, kinds_by_wording(game_version), plain_wording, used)
    return build(class_data, all_spells, game_version, tag or _tag_of(game_version),
                 touch_spell_rows.incurable_states(tables), touch_spell_rows.state_names(tables))


def read_retro(game_version: str, folder: Optional[Path], tag: Optional[str]
               ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    tables = retro_spell_rows.read_tables(
        folder or retro_release.raw_dir(retro_release.release_of(game_version)))
    class_data, all_spells = retro_spell_rows.transformed(tables)
    gds.AP_COST_GROWS = {}
    gds.AP_GAIN_FROM_THE_CARD = {}
    gds.CLIENT_ONLY_EFFECTS = frozenset()
    kinds = kinds_by_wording(game_version)
    retro_spell_rows.check_signs(tables, all_spells, lambda row: kinds.get(wording_of(row)))
    return build(class_data, all_spells, game_version, tag or _tag_of(game_version),
                 retro_spell_rows.incurable_states(tables), retro_spell_rows.state_names(tables))


def read_version(game_version: str, data: Optional[Path], tag: Optional[str] = None
                 ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    if game_version in TOUCH_VERSIONS:
        return read_touch(game_version, data, tag)
    if game_version in RETRO_VERSIONS:
        return read_retro(game_version, data, tag)
    data = data or ROOT / "itemscraper"
    suffix = gds.SUFFIX_BY_VERSION[game_version]
    class_data = gds.load_json(data / ("transformed_class_spells%s.json" % suffix))
    gone = set(gds.CHARACTER_CLASSES) - set(class_data) - ABSENT_CLASSES.get(game_version, frozenset())
    if gone:
        raise SystemExit("%s has no spell file entry for %s" % (game_version, ", ".join(sorted(gone))))
    all_spells = gds.load_json(data / ("transformed_spells%s.json" % suffix))
    tag = tag or _tag_of(game_version)
    gds.AP_COST_GROWS = gds.AP_COST_GROWS_BY_VERSION[game_version]
    # The AP a cast gives back is read from its rows
    gds.AP_GAIN_FROM_THE_CARD = {}
    gds.CLIENT_ONLY_EFFECTS = frozenset()
    if game_version == "dofus2":
        raw = gds.load_json(data / "raw" / tag / "spell_levels.json")
        _mark_client_only(all_spells, raw)
        for payload in class_data.values():
            _mark_client_only(payload.get("spells") or [], raw)
    return build(class_data, all_spells, game_version, tag, incurable_states(data, tag),
                 state_names(data, tag))


def _write(path: Path, payload: Mapping[str, Any], indent: Optional[int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=indent,
                  separators=(",", ":") if indent is None else None)
        handle.write("\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-version", choices=sorted(WORDINGS_BY_VERSION), default="dofus3")
    parser.add_argument("--tag", help="Raw folder to read, the version the site serves when left out")
    parser.add_argument("--data", type=Path,
                        help="Folder of the transformed spells and raw/, itemscraper when left out; for "
                             "Touch, a folder of saved <table>_<language>.json, its channel when left out; "
                             "for Retro, a folder of <table>_fr.json, the release's raw folder when left out")
    parser.add_argument("--out", type=Path, default=ROOT / "fashionsite" / "chardata" / "defense_rows")
    parser.add_argument("--report", type=Path, default=ROOT / "itemscraper" / "defense_report")
    args = parser.parse_args(argv)
    generated, report = read_version(args.game_version, args.data, args.tag)
    _write(args.out / ("%s.json" % args.game_version), generated, None)
    _write(args.report / ("%s.json" % args.game_version), report, 1)
    print("%s: %d spells, %d rows, %s" % (args.game_version, report["spells"], report["rows"],
                                          report["classified"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
