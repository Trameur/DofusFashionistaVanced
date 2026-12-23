#!/usr/bin/env python3
"""Store which spells that items and sets give protect their wearer, into chardata/item_protections/<version>.json.

    python -m itemscraper.store_item_protections --game-version dofus3|beta
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT, ROOT / "fashionistapulp"):
    if str(folder) not in sys.path:
        sys.path.append(str(folder))

try:
    from . import generate_defense_spells as defense
except ImportError:
    import generate_defense_spells as defense

from fashionistapulp.structure import get_structure, set_current_game_version  # noqa: E402

VERSIONS = ("dofus3", "beta")
OUTPUT_DIR = ROOT / "fashionsite" / "chardata" / "item_protections"
FIRST_GRADE = 1
# Worded by the spells of items and by no class spell
ITEM_WORDINGS = {"#1 to #2% neutral resistance": "resist_percent",
                 "-#1 to -#2% resistance": "resist_percent_lost"}
GOES_TO_THE_WEARER = frozenset((defense.STEAL, "heal_attacker"))
HARMS = frozenset(("erosion",))
ALL_FIGHT = 63
ON_THE_WEARER = frozenset(("C", "a,A"))
FROM_A_HIT = frozenset(("received_multiplier", "heal_percent_suffered"))


def _runs(effect):
    """(spell id, grade) the row runs, or None."""
    if defense.wording_of(effect) == "#1" or effect.get("effect_id") in defense.gds.PLACED_BY_EFFECT:
        dice = effect.get("dice") or {}
        return dice.get("min"), dice.get("max")
    return None


def rows_of(spells, spell_id, grade=FIRST_GRADE):
    """Every effect row of the spell at this grade and of the grades and spells it runs."""
    waiting, seen = [(spell_id, grade)], set()
    while waiting:
        number, grade = waiting.pop()
        if (number, grade) in seen:
            continue
        seen.add((number, grade))
        for level in (spells.get(number) or {}).get("levels") or []:
            if level.get("grade") != grade:
                continue
            for effect in level.get("effects") or []:
                if _runs(effect):
                    waiting.append(_runs(effect))
                yield effect


def _kind_of(effect, kinds, spells):
    """The defensive kind of a row, whoever it lands on, or None."""
    wording = defense.wording_of(effect)
    if wording in ITEM_WORDINGS:
        return ITEM_WORDINGS[wording]
    side, kind = defense.classify(effect, kinds, spells)
    if side == defense.DAMAGE and defense.STEAL_WORDING.search(wording):
        return defense.STEAL
    return kind if side == defense.DEFENSIVE else None


def protection_of(effect, kinds, spells):
    """The kind of the protection a row gives the wearer of the item, or None."""
    kind = _kind_of(effect, kinds, spells)
    if kind is None:
        return None
    if kind in GOES_TO_THE_WEARER:
        return kind
    if kind in HARMS or kind.endswith("_lost"):
        return None
    if kind == "received_multiplier" and (effect.get("dice") or {}).get("min", 100) >= 100:
        return None
    letters = set(defense._tokens(effect.get("target_mask")))
    return kind if "C" in letters or letters & defense.CASTER_IN_THE_ZONE else None


def protections(spells, spell_ids, kinds):
    """{spell id: the kinds of protection it gives}, the spells that give none left out."""
    found = {}
    for spell_id in sorted(spell_ids):
        if spell_id not in spells:
            raise SystemExit("spell %s, which an item or a set gives, is not in the client's file" % spell_id)
        given = {protection_of(effect, kinds, spells) for effect in rows_of(spells, spell_id)} - {None}
        if given:
            found[spell_id] = sorted(given)
    return found


def _triggers(effect):
    return (effect.get("triggers") or "").split("|")


def turns_of(effect, start, on_a_hit, first_cast):
    """The turns of the fight on which a row acts whatever happens, once its spell is cast on turn start, () when the fight decides."""
    if effect.get("random") or effect.get("target_mask") not in ON_THE_WEARER:
        return ()
    start += effect.get("delay") or 0
    triggers = _triggers(effect)
    lasts = effect.get("effect_trigger_duration") or 0
    if triggers == ["I"]:
        duration = effect.get("duration") or 0
        return range(start, start + max(duration, 1)) if duration >= 0 else ()
    if not 0 < lasts < ALL_FIGHT:
        return ()
    if triggers == ["TB"] and first_cast:
        return range(start, start + lasts + 1)
    return range(start, start + lasts) if on_a_hit and "D" in triggers else ()


def protection_turns(spells, spell_id, kinds):
    """(amounts the turn number alone decides, whether the fight decides others): each amount has its kind, its first and last turns, and every how many turns it comes back."""
    landed, every, by_fight = {}, {}, False
    waiting = [(spell_id, FIRST_GRADE, 1, {})]
    while waiting:
        number, grade, start, casts = waiting.pop()
        again = casts.get((number, grade))
        if again:
            every.update({cast + (turn,): start - again for cast, turn in casts.items() if start > again <= turn})
            continue
        cast = (number, grade, start)
        casts = {**casts, (number, grade): start}
        for level in (spells.get(number) or {}).get("levels") or []:
            for effect in level.get("effects") or [] if level.get("grade") == grade else []:
                if defense.gds._client_only(effect):
                    continue
                run = _runs(effect)
                given = [row for row in (rows_of(spells, *run) if run else [effect])
                         if not defense.gds._client_only(row) and (
                             protection_of(row, kinds, spells) if run else _kind_of(row, kinds, spells))]
                on_a_hit = bool(given) and all(_kind_of(row, kinds, spells) in FROM_A_HIT for row in given)
                turns = turns_of(effect, start, on_a_hit, len(casts) == 1)
                if run and not (on_a_hit and "D" in _triggers(effect)):
                    waiting += [run + (turn, casts) for turn in turns]
                elif turns:
                    for turn, row in itertools.product(turns, given):
                        rows = landed.setdefault((turn, _kind_of(row, kinds, spells), cast), {})
                        number_of = row.get("effect_id")
                        rows[number_of] = rows.get(number_of, 0) + ((row.get("dice") or {}).get("min") or 0)
                by_fight = by_fight or not turns and any(protection_of(row, kinds, spells) for row in given)
    amounts = []
    for turn, kind, cast in sorted(landed):
        for amount in sorted(set(landed[turn, kind, cast].values())):
            one = {"kind": kind, "amount": amount, "first": turn, "last": turn}
            before = next((old for old in amounts if dict(one, first=old["first"], last=turn - 1) == old), None)
            if cast in every:
                amounts.append(dict(one, every=every[cast]))
            elif before:
                before["last"] = turn
            else:
                amounts.append(one)
    return amounts, by_fight


def collect(game_version, data, tag=None):
    set_current_game_version(game_version)
    spells = defense.gds.load_json(
        data / ("transformed_spells%s.json" % defense.gds.SUFFIX_BY_VERSION[game_version]))
    spells = {spell["ankama_id"]: spell for spell in spells}
    kinds = defense.kinds_by_wording(game_version)
    found = protections(spells, get_structure(game_version).passive_sources, kinds)
    turns = {spell_id: protection_turns(spells, spell_id, kinds) for spell_id in found}
    return {"game_version": game_version, "data_version": tag or defense._tag_of(game_version),
            "spells": {str(spell_id): given for spell_id, given in found.items()},
            "turns": {str(spell_id): amounts for spell_id, (amounts, _by_fight) in turns.items() if amounts},
            "by_fight": [spell_id for spell_id, (_amounts, by_fight) in turns.items() if by_fight]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-version", choices=VERSIONS, default="dofus3")
    parser.add_argument("--tag", help="The version the spells come from, the one the site serves when left out")
    parser.add_argument("--data", type=Path, default=ROOT / "itemscraper",
                        help="Folder of the transformed spells")
    parser.add_argument("--out", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args(argv)
    payload = collect(args.game_version, args.data, args.tag)
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / ("%s.json" % args.game_version), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1)
        handle.write("\n")
    print("%s: %d spells of items and sets protect their wearer" % (args.game_version, len(payload["spells"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
