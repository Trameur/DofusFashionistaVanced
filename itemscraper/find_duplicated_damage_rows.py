"""Find spell damage rows Ankama left in the data twice: a patch that doubles the rows without moving the AP cost or the values duplicated the row."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from itemscraper.get_spells import _load_datacenter_table, _unwrap_array, effect_id_of

RAW_ROOT = Path("itemscraper/raw")
DEFAULT_OUTPUT = Path("itemscraper/duplicated_damage_rows.json")
DAMAGE_EFFECT_IDS = {96, 97, 98, 99}


def _version_key(name: str) -> Tuple[int, ...]:
    parts = []
    for chunk in name.split("."):
        try:
            parts.append(int(chunk))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def _snapshot(directory: Path) -> Dict[int, Tuple[List[Any], Any, Set[Any], List[Any]]]:
    spells = _load_datacenter_table(directory / "spells.json")
    levels = _load_datacenter_table(directory / "spell_levels.json")
    out: Dict[int, Tuple[List[Any], Any, Set[Any], List[Any]]] = {}
    for spell_id, spell in spells.items():
        level_ids = _unwrap_array(spell.get("spellLevels"))
        if not level_ids:
            continue
        level = levels.get(int(level_ids[-1]))
        if not level:
            continue
        effects = _unwrap_array(level.get("effects"))
        hits = [effect for effect in effects
                if effect_id_of(effect) in DAMAGE_EFFECT_IDS and effect.get("diceNum")]
        if hits:
            out[int(spell_id)] = (
                [(effect_id_of(effect), effect.get("diceNum"), effect.get("diceSide"),
                  effect.get("targetMask")) for effect in hits],
                level.get("apCost"),
                {effect.get("effectUid") for effect in effects} - {None},
                [effect.get("effectUid") for effect in hits])
    return out


def find(raw_root: Path) -> Dict[str, Dict[str, Any]]:
    tags = sorted((path.name for path in raw_root.iterdir()
                   if (path / "spell_levels.json").exists()), key=_version_key)
    if len(tags) < 2:
        return {}
    snapshots = {tag: _snapshot(raw_root / tag) for tag in tags}
    found: Dict[str, Dict[str, Any]] = {}
    for older, newer in zip(tags, tags[1:]):
        before, after = snapshots[older], snapshots[newer]
        for spell_id, (rows, ap_cost, known, _uids) in before.items():
            later = after.get(spell_id)
            if not later:
                continue
            new_rows, new_ap, _known, new_uids = later
            if new_ap != ap_cost or len(new_rows) != 2 * len(rows):
                continue
            if new_rows[:len(rows)] != rows or new_rows[len(rows):] != rows:
                continue
            if known.issuperset(new_uids):
                # No row was added: another one, a steal say, became a hit of these values
                continue
            found[str(spell_id)] = {"kept": len(rows),
                                    "seen": "%s -> %s" % (older, newer)}
    return found


def no_longer_comparable(output: Path, raw_root: Path) -> Dict[str, Dict[str, Any]]:
    """The spells of the last run whose two dumps are not both on this disk, so this run cannot find them again."""
    if not output.exists():
        return {}
    listed = json.loads(output.read_text(encoding="utf-8"))
    return {spell_id: entry for spell_id, entry in listed.items()
            if not all((raw_root / tag / "spell_levels.json").exists()
                       for tag in entry["seen"].split(" -> "))}


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-root", type=Path, default=RAW_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if not args.raw_root.is_dir():
        print("No raw root at %s" % args.raw_root, file=sys.stderr)
        return 1
    kept = no_longer_comparable(args.output, args.raw_root)
    found = {**kept, **find(args.raw_root)}
    args.output.write_text(
        json.dumps(found, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8")
    print("Wrote %d duplicated-row spells -> %s" % (len(found), args.output))
    if kept:
        print("Kept from the last run, their dumps are not on this disk: %s" % ", ".join(sorted(kept)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
