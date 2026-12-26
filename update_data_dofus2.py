#!/usr/bin/env python3
"""
update_data_dofus2.py - DofusFashionista data pipeline for Dofus 2

Usage:
    python update_data_dofus2.py                         # full update (current dofus2 version)
    python update_data_dofus2.py --version 2.73.3.14     # update + bump dofus2 version
    python update_data_dofus2.py --skip-images           # skip all image steps (faster)
    python update_data_dofus2.py --images-only           # only run image steps
    python update_data_dofus2.py --no-resize             # skip 60x60 resize step

client_data_dofus2.py first writes itemscraper/raw/<version> from the files Ankama
serves to its launcher, and the steps read it. --community-sources goes back to
dofusdude's API and releases.

Pipeline steps:
    items/download      get_equipments.py     -> itemscraper/dofus2/all_*.json
    data/download       download_raw_data.py  -> itemscraper/raw/<version>/items.json
    items/transform     get_equipments2.py    -> itemscraper/dofus2/transformed_equipment.json
    items/dump          get_equipments3.py    -> item_db_dumped_dofus2.dump
    items/load-db       load_item_db.py       -> items_dofus2.db
    items/obtainment    store_item_obtainment.py -> recipes/descriptions in items_dofus2.db
    item-images         get_equipments4.py    -> static item images (shared with dofus3)
    monsters/grades     store_dofus2_monster_grades.py -> monster_grades in items_dofus2.db
    monsters/spells     store_monster_spells.py -> monster spells, levels and damage rows in items_dofus2.db
    spells/download     download_raw_data.py  -> itemscraper/raw/<version>/
    spells/d2o-tables   download_d2o_tables.py -> raw/<version>/spell_levels.json (Ankama CDN)
    spells/transform    get_spells.py         -> itemscraper/transformed_spells_dofus2.json
    spells/constants    generate_damage_spells.py -> dofus_constants_dofus2.py
    spells/defense      generate_defense_spells.py -> defense_rows/dofus2.json
    spells/tooltips     store_spell_tooltips.py -> spell_tooltips (what a named spell does)
    spells/modifiers    store_spell_modifiers.py -> spell_modifiers/dofus2.json
    stats/starting      store_starting_stats.py -> starting_stats/dofus2.json
    items/weapon-conversions store_weapon_conversions.py -> weapon_conversions/dofus2.json
    items/transcendence store_transcendence_runes.py -> transcendence/dofus2.json
    monster-images      download_monster_images.py -> static monsters/dofus2/96/
    spell-icons         store_dofus2_spell_icons.py -> spells/dofus2/ (the renamed ones)
    resize              resize_images.py      -> 60x60 thumbnails
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = Path(__file__).resolve().parent
ITEMSCRAPER = ROOT / "itemscraper"
PY = sys.executable

DOFUS2_API_URL = "https://api.dofusdu.de/dofus2/"
DOFUS2_REPO = "dofusdude/dofus2-main"
DOFUS2_DUMP = str(ROOT / "fashionistapulp" / "fashionistapulp" / "item_db_dumped_dofus2.dump")
DOFUS2_WORK_DIR = str(ITEMSCRAPER / "dofus2")

NOTICE_KEYWORDS = [
    "attention", "warning", "could not find", "missing",
    "need attention", "not found", "updated", "removed for",
    "modified name", "ebony dofus", "mismatch",
]
NOISE_PATTERNS = [
    r"^\s*$",
    r"successfully saved",
    r"database import completed",
    r"permissions set",
    r"^\d+ files? correctly",
    r"^wrote \d+",
    r"\[exists\]",
    r"^\s*->\s+\S+:\s+[\d.]+\s+MB",
    r"^progress:\s*\d+%",
    r"^skipping .+change below",
    r"^skipping ",
    r"^updated damage_spells",
    r"damage_spells already up to date",
]


def _is_noise(line: str) -> bool:
    low = line.lower()
    return any(re.search(p, low) for p in NOISE_PATTERNS)


def _is_notice(line: str) -> bool:
    low = line.lower()
    return any(k in low for k in NOTICE_KEYWORDS)


def get_env() -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    return env


def run_step(label: str, cmd: list, cwd: Path | None = None) -> tuple[bool, list[str]]:
    print(f"\n[{label}]")
    t0 = time.time()
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd or ROOT),
        env=get_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines: list[str] = []
    for raw in proc.stdout:
        line = raw.rstrip()
        lines.append(line)
        if not _is_noise(line):
            print(f"  {line}")
    proc.wait()
    elapsed = time.time() - t0
    ok = proc.returncode == 0
    status = "ok" if ok else "FAILED"
    print(f"  {status} ({elapsed:.1f}s)")
    return ok, lines


def extract_notices(lines: list[str]) -> list[str]:
    return [l.strip() for l in lines if _is_notice(l)]


def refetch_if_cut_short(raw_dir: Path) -> list[str]:
    """--no-skip-existing when a cached file does not close its JSON: a download cut short."""
    for name in ("items.json", "breeds.json", "en.json"):
        path = raw_dir / name
        if not path.exists():
            continue
        with open(path, "rb") as handle:
            handle.seek(max(0, path.stat().st_size - 64))
            if not handle.read().rstrip().endswith((b"]", b"}")):
                return ["--no-skip-existing"]
    return []


def set_patch_started(content: str, key: str, patch: str) -> str:
    today = datetime.now(timezone.utc).date().isoformat()
    new_content, found = re.subn(
        r"(PATCH_TIMELINE\s*=\s*\{.*?'%s'\s*:\s*\[.*?)(\n[ \t]*\],)" % key,
        f"\\g<1>\n        ('{today}', '{patch}'),\\g<2>",
        content,
        count=1,
        flags=re.S,
    )
    if found:
        print(f"[version] {key} patch {patch} started {today}")
    else:
        print(f"[version] no PATCH_TIMELINE entry for {key}, set it by hand")
    return new_content


def set_dofus2_version(new_version: str) -> str:
    version_file = ROOT / "fashionista_version.py"
    content = version_file.read_text(encoding="utf-8")
    match = re.search(r'FASHIONISTA_DOFUS2_VERSION\s*=\s*"([^"]+)"', content)
    old_v = match.group(1) if match else "?"
    if old_v == new_version:
        print(f"[version] dofus2 already {new_version}")
        return new_version
    new_content = re.sub(
        r'(FASHIONISTA_DOFUS2_VERSION\s*=\s*)"[^"]+"',
        f'\\1"{new_version}"',
        content,
    )
    if old_v.split(".")[:2] != new_version.split(".")[:2]:
        new_content = set_patch_started(
            new_content, "dofus2", ".".join(new_version.split(".")[:2]))
    version_file.write_text(new_content, encoding="utf-8")
    print(f"[version] dofus2 {old_v} -> {new_version}")
    return new_version


def get_current_dofus2_version() -> str:
    sys.path.insert(0, str(ROOT))
    import importlib
    if "fashionista_version" in sys.modules:
        importlib.reload(sys.modules["fashionista_version"])
    from fashionista_version import FASHIONISTA_DOFUS2_VERSION
    return FASHIONISTA_DOFUS2_VERSION


def main() -> None:
    parser = argparse.ArgumentParser(
        description="DofusFashionista data pipeline for Dofus 2",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--version", metavar="TAG", help="New dofus2 version tag (e.g. 2.73.3.14)")
    parser.add_argument("--skip-images", action="store_true", help="Skip all image steps")
    parser.add_argument("--images-only", action="store_true", help="Only run image steps")
    parser.add_argument("--no-resize", action="store_true", help="Skip 60x60 resize step")
    parser.add_argument("--from-client", action="store_true", default=True,
                        help="The default: read the data, resource icons and monster pictures of the version in the files "
                             "Ankama serves to its launcher, nothing asked from dofusdude")
    parser.add_argument("--community-sources", dest="from_client", action="store_false",
                        help="Go back to dofusdude for what the client gives")
    args = parser.parse_args()
    if args.from_client:
        args.version = args.version or get_current_dofus2_version()
        ok, _ = run_step("client/download", [PY, "client_data_dofus2.py", "--version", args.version,
                                             "--out", str(ITEMSCRAPER / "raw" / args.version),
                                             *(["--no-icons"] if args.skip_images else [])], ITEMSCRAPER)
        if not ok:
            parser.exit(1, "client/download failed, nothing imported; --community-sources reads dofusdude instead\n")

    t_total = time.time()
    all_notices: list[str] = []
    failed_steps: list[str] = []

    if args.version:
        version = args.version
    else:
        version = get_current_dofus2_version()
        print(f"[version] dofus2 {version}")

    do_data = not args.images_only
    do_images = not args.skip_images

    print(f"\n{'-'*60}")
    print(f"  DofusFashionista update - DOFUS 2 - version {version}")
    flags = []
    if args.images_only: flags.append("images-only")
    if args.skip_images: flags.append("skip-images")
    if args.no_resize: flags.append("no-resize")
    if flags: print(f"  Flags: {', '.join(flags)}")
    print(f"{'-'*60}")

    def step(label: str, cmd: list, cwd: Path | None = None) -> bool:
        ok, lines = run_step(label, cmd, cwd)
        all_notices.extend(extract_notices(lines))
        if not ok:
            failed_steps.append(label)
        return ok

    constants_dofus2 = ROOT / "fashionistapulp" / "fashionistapulp" / "dofus_constants_dofus2.py"
    constants_src = ROOT / "fashionistapulp" / "fashionistapulp" / "dofus_constants.py"
    if not constants_dofus2.exists():
        shutil.copy(constants_src, constants_dofus2)
        print(f"[constants] bootstrapped dofus_constants_dofus2.py from dofus_constants.py")

    if do_data and args.from_client:
        step("items/download", [PY, "get_equipments.py", "--api-url", DOFUS2_API_URL, "--work-dir", DOFUS2_WORK_DIR,
                                "--mapped-dir", str(ITEMSCRAPER / "raw" / version)], cwd=ITEMSCRAPER)
    elif do_data:
        step("items/download", [PY, "get_equipments.py", "--api-url", DOFUS2_API_URL, "--work-dir", DOFUS2_WORK_DIR],
             cwd=ITEMSCRAPER)
        # The equip criteria as the game writes them, and the class names they use
        step("data/download", [
            PY, "-m", "itemscraper.download_raw_data",
            "--repo", DOFUS2_REPO,
            "--tag", version,
            "--filter", "items.json",
            "--filter", "breeds.json",
            "--filter", "en.json",
            "--filter", "effects.json",
            "--filter", "spells.json",
            "--filter", "spell_levels.json",
            "--filter", "fr.json",
            "--filter", "es.json",
            "--filter", "pt.json",
            "--filter", "de.json",
            *refetch_if_cut_short(ITEMSCRAPER / "raw" / version),
        ])
    if do_data:
        step("items/transform", [PY, "get_equipments2.py", "--work-dir", DOFUS2_WORK_DIR,
                                 "--raw-dir", str(ITEMSCRAPER / "raw" / version),
                                 "--game-version", "dofus2"], cwd=ITEMSCRAPER)
        step("items/dump", [PY, "get_equipments3.py", "--input-dir", DOFUS2_WORK_DIR, "--dump-output", DOFUS2_DUMP], cwd=ITEMSCRAPER)
        step("items/load-db", [PY, "load_item_db.py", "--game-version", "dofus2"])
        # Descriptions, recipes, and the ingredient table drops/store reads
        step("items/obtainment", [
            PY, "store_item_obtainment.py",
            "--game-version", "dofus2",
            str(ITEMSCRAPER / "dofus2"),
        ], cwd=ITEMSCRAPER)

    if do_images:
        step("item-images", [
            PY, "get_equipments4.py",
            "--game-version", "dofus2",
            "--input-file", str(ITEMSCRAPER / "dofus2" / "transformed_equipment.json"),
            *(["--first-hand"] if args.from_client else []),
        ], cwd=ITEMSCRAPER)
        icons = ["--local-icons", str(ITEMSCRAPER / "raw" / version / "img" / "item")] if args.from_client else []
        step("resource-icons", [PY, "download_resource_icons.py", "--game-version", "dofus2", *icons],
             cwd=ITEMSCRAPER)

    if do_data and not args.from_client:
        step("spells/download", [
            PY, "-m", "itemscraper.download_raw_data",
            "--repo", DOFUS2_REPO,
            "--tag", version,
            "--filter", "spell",
            "--filter", "effects.json",
            "--filter", "breeds.json",
            "--filter", "monsters.json",
            "--filter", "recipes.json",
            "--filter", "en.json",
            "--filter", "fr.json",
            "--filter", "es.json",
            "--filter", "pt.json",
            "--filter", "de.json",
        ])
        # The dofusdude mirror has no spell_levels.json for 2.73: decode it from Ankama's CDN
        step("spells/d2o-tables", [
            PY, "download_d2o_tables.py",
            "--game-version", "dofus2",
            "--tag", version,
            "SpellLevels", "SpellVariants",
        ], cwd=ITEMSCRAPER)
    if do_data:
        step("spells/transform", [
            PY, "-m", "itemscraper.get_spells",
            "--tag", version,
            "--output", "itemscraper/transformed_spells_dofus2.json",
            "--class-output", "itemscraper/transformed_class_spells_dofus2.json",
            # Own file: 2.73 writes non-breaking spaces in German names that Dofus 3 writes plain
            "--names-output", "itemscraper/transformed_spell_names_dofus2.json",
        ])
        step("spells/constants", [
            PY, "-m", "itemscraper.generate_damage_spells",
            "--game-version", "dofus2", "--tag", version,
            "--class-json", "itemscraper/transformed_class_spells_dofus2.json",
            "--spells-json", "itemscraper/transformed_spells_dofus2.json",
            "--constants", "fashionistapulp/fashionistapulp/dofus_constants_dofus2.py",
        ])
        step("spells/defense", [
            PY, "-m", "itemscraper.generate_defense_spells",
            "--game-version", "dofus2", "--tag", version,
        ])
        step("spells/reference", [
            PY, "itemscraper/store_spell_reference.py",
            "--game-version", "dofus2", "--tag", version,
        ])
        # Tooltip for the spells an item names; reads the spell text, no spell level needed
        step("spells/tooltips", [
            PY, "-m", "itemscraper.store_spell_tooltips",
            "--game-version", "dofus2", "--tag", version,
        ])
        step("spells/modifiers", [
            PY, "-m", "itemscraper.store_spell_modifiers",
            "--game-version", "dofus2", "--tag", version,
        ])
        step("stats/starting", [
            PY, "itemscraper/store_starting_stats.py",
            "--game-version", "dofus2", "--tag", version,
        ])
        step("items/weapon-conversions", [
            PY, "itemscraper/store_weapon_conversions.py",
            "--game-version", "dofus2", "--tag", version,
        ])
        step("items/transcendence", [
            PY, "itemscraper/store_transcendence_runes.py",
            "--game-version", "dofus2", "--tag", version,
        ])
        # Monster drops -> item_drops / monster_names in items_dofus2.db (encyclopedia "Dropped by").
        step("drops/transform", [
            PY, "get_monsters.py",
            "--dataset-dir", f"raw/{version}",
            "--output", "transformed_drops_dofus2.json",
        ], cwd=ITEMSCRAPER)
        step("drops/store", [
            PY, "store_drops.py",
            "--drops", "transformed_drops_dofus2.json",
            "--game-version", "dofus2",
        ], cwd=ITEMSCRAPER)
        # Monster stats per grade -> monster_grades (level range in the encyclopedia)
        step("monsters/grades", [
            PY, "store_dofus2_monster_grades.py",
            "--raw-dir", f"raw/{version}",
        ], cwd=ITEMSCRAPER)
        step("monsters/spells", [
            PY, "store_monster_spells.py",
            "--game-version", "dofus2", "--tag", version,
        ], cwd=ITEMSCRAPER)
        # Craft professions -> item_craft_jobs / job_names ("Crafted by ").
        jobs_file = []
        if not args.from_client:
            # No jobs.json in the release: job ids are stable since 2.44, borrow dofus3's table
            from fashionista_version import FASHIONISTA_VERSION as _dofus3_version
            step("craftjobs/jobs-table", [
                PY, "-m", "itemscraper.download_raw_data",
                "--tag", _dofus3_version,
                "--filter", "jobs.json",
            ])
            jobs_file = ["--jobs-file", f"raw/{_dofus3_version}/jobs.json"]
        step("craftjobs/transform", [
            PY, "get_craft_jobs.py",
            "--dataset-dir", f"raw/{version}",
            *jobs_file,
            "--output", "transformed_craft_jobs_dofus2.json",
        ], cwd=ITEMSCRAPER)
        step("craftjobs/store", [

            PY, "store_craft_jobs.py",
            "--jobs", "transformed_craft_jobs_dofus2.json",
            "--game-version", "dofus2",
        ], cwd=ITEMSCRAPER)

        # Dofus 3 skins, by ankama id, else by type and name where Dofus 3 renumbered
        step("item-skins", [PY, "store_item_skins.py", "--game-version", "dofus2",
                            "--input", "item_skins.json",
                            "--names", "item_skins_by_name.json"], cwd=ITEMSCRAPER)

    # Manual fixes last, so they survive whatever the stores rebuilt.
    step("items/corrections", [
        PY, "store_item_corrections.py", "--game-version", "dofus2",
    ], cwd=ITEMSCRAPER)

    # Refresh the runtime-translated strings so makemessages keeps them
    step("dynamic-translations", [PY, "generate_dynamic_translations.py"], cwd=ITEMSCRAPER)

    if do_images:
        # Read from monster_names, which the drops and monster steps above write
        if args.from_client:
            step("monster-images", [PY, "download_monster_images.py", "--game-version", "dofus2",
                                    "--client-dir", str(ITEMSCRAPER / "raw" / version)], cwd=ITEMSCRAPER)
        # No spell image archive in the Dofus 2 release: icons come from the Dofus 3 pool by id
        step("spell-icons", [PY, "store_dofus2_spell_icons.py"], cwd=ITEMSCRAPER)

    if do_images and not args.no_resize:
        step("resize", [PY, "resize_images.py"])


    # Tables that lost rows, items whose row id moved
    step("verify/rebuild", [PY, "check_rebuild.py", "--only", "dofus2"],
         cwd=ITEMSCRAPER)

    elapsed = time.time() - t_total
    print(f"\n{'='*60}")
    print(f"  Dofus 2 update complete - {elapsed:.0f}s")
    print(f"{'='*60}")

    if failed_steps:
        print(f"\nFAILED steps ({len(failed_steps)}):")
        for s in failed_steps:
            print(f"   - {s}")

    seen: set[str] = set()
    unique_notices = [n for n in all_notices if not (n in seen or seen.add(n))]

    if unique_notices:
        print(f"\nWarnings / items to review ({len(unique_notices)}):")
        for n in unique_notices:
            print(f"   - {n}")
    else:
        print("\nNo warnings")

    if failed_steps:
        sys.exit(1)
    if do_data and args.version:
        set_dofus2_version(version)


if __name__ == "__main__":
    main()
