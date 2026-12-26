#!/usr/bin/env python3
"""
update_data.py - Full DofusFashionista data pipeline

Usage:
    python update_data.py                         # full update (current version)
    python update_data.py --version 3.5.16.20     # update + bump version
    python update_data.py --skip-images           # skip all image steps (faster)
    python update_data.py --images-only           # only run image steps
    python update_data.py --no-resize             # skip 60x60 resize step
    python update_data.py --version 3.8.2.5 --local-raw itemscraper/raw/3.8.2.5
                                                  # data from our own client extraction

With --local-raw the folder holds the doduda 0.7.5 extraction laid out like a
dofusdude release (LOCAL_RAW_FILES) and its MAPPED_ITEMS, MAPPED_SETS and
MAPPED_RECIPES.json. Nothing is downloaded from dofusdude's releases; the
images still come from the usual sources.

Without it that folder is written first by client_data.py, from the files Ankama
serves to its launcher, and the images are read from it too. It needs the UnityPy
package. --community-sources goes back to dofusdude's API and releases.

Pipeline steps:
    items/download      get_equipments.py     -> itemscraper/all_*.json
    data/download       download_raw_data.py  -> itemscraper/raw/<version>/items.json
    items/transform     get_equipments2.py    -> itemscraper/transformed_equipment.json
    items/dump          get_equipments3.py    -> item_db_dumped.dump
    items/load-db       load_item_db.py       -> items.db
    items/obtainment    store_item_obtainment.py -> recipes/descriptions in items.db
    item-images         get_equipments4.py    -> static item images
    spells/download     download_raw_data.py  -> itemscraper/raw/<version>/
    spells/transform    get_spells.py         -> itemscraper/transformed_spells.json
    spells/duplicates   find_duplicated_damage_rows.py -> itemscraper/duplicated_damage_rows.json
    spells/variants     store_spell_variants.py -> spell_variants.json (dofus3 entry)
    spells/reference    store_spell_reference.py -> spell_reference/dofus3.json
    stats/starting      store_starting_stats.py -> starting_stats/dofus3.json
    items/weapon-conversions store_weapon_conversions.py -> weapon_conversions/dofus3.json
    items/dracorunes    store_dracorunes.py   -> dracorunes/dofus3.json (only if the dump has runes)
    items/transcendence store_transcendence_runes.py -> transcendence/dofus3.json
    spells/states       store_spell_states.py -> spell_states/dofus3.json
    spells/constants    generate_damage_spells.py -> dofus_constants.py
    spells/defense      generate_defense_spells.py -> defense_rows/dofus3.json
    spells/protections  store_item_protections.py -> item_protections/dofus3.json
    spells/given        store_given_spells.py -> given_spell_tables/dofus3.json
    items/effect-rows   store_item_effect_rows.py -> item_effect_rows/dofus3.json
    spells/summons      store_summon_damage.py -> summon_damage/dofus3.json
    spells/tooltips     store_spell_tooltips.py -> spell_tooltips (what a named spell does)
    spells/modifiers    store_spell_modifiers.py -> spell_modifiers/dofus3.json
    spell-images        download_spell_images.py  -> static spell icons
    resize              resize_images.py      -> 60x60 thumbnails
    elements/defaults   store_default_elements -> default_elements/dofus3.json
    presets/golden      REGENERATE_GOLDEN_PRESETS=1 preset test -> golden_presets/*.json
"""

from __future__ import annotations

import argparse
import os
import re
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
TEST_SETTINGS = ROOT / "fashionsite" / "fashionsite" / "settings_test.py"
GOLDEN_FLAG = "REGENERATE_GOLDEN_PRESETS"
GOLDEN_TESTS = "chardata.tests_every_preset_keeps_its_weights_and_minimums"
LOCAL_RAW_FILES = ("items.json", "item_sets.json", "mounts.json", "breeds.json", "effects.json", "spells.json", "spell_levels.json",
                   "spell_pairs.json", "spell_scripts.json", "spell_states.json", "spell_types.json",
                   "spell_variants.json", "bomb_spells.json", "companion_spells.json",
                   "custom_breed_spells.json", "forgettable_spells.json",
                   "monsters.json", "subareas.json", "recipes.json", "jobs.json", "spell_images_96.tar.gz",
                   "en.json", "fr.json", "es.json", "pt.json", "de.json",
                   "MAPPED_ITEMS.json", "MAPPED_SETS.json", "MAPPED_RECIPES.json")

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
    r"\[exists\]",                        # download_raw_data: cached asset lines
    r"^\s*->\s+\S+:\s+[\d.]+\s+MB",     # download_raw_data: per-chunk progress
    r"^progress:\s*\d+%",               # get_equipments4: per-percent progress
    r"^skipping .+change below",        # get_equipments4: per-image skip
    r"^skipping ",                      # get_equipments3: unsupported stat/type names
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


def set_patch_started(content: str, key: str, patch: str, quiet: bool = False) -> str:
    today = datetime.now(timezone.utc).date().isoformat()
    new_content, found = re.subn(
        r"(PATCH_TIMELINE\s*=\s*\{.*?'%s'\s*:\s*\[.*?)(\n[ \t]*\],)" % key,
        f"\\g<1>\n        ('{today}', '{patch}'),\\g<2>",
        content,
        count=1,
        flags=re.S,
    )
    if quiet:
        return new_content
    if found:
        print(f"[version] {key} patch {patch} started {today}")
    else:
        print(f"[version] no PATCH_TIMELINE entry for {key}, set it by hand")
    return new_content


def set_version(new_version: str) -> str:
    version_file = ROOT / "fashionista_version.py"
    content = version_file.read_text(encoding="utf-8")
    match = re.search(r'FASHIONISTA_VERSION\s*=\s*"([^"]+)"', content)
    old_v = match.group(1) if match else "?"
    if old_v == new_version:
        print(f"[version] already {new_version}")
        return new_version
    new_content = re.sub(
        r'(FASHIONISTA_VERSION\s*=\s*)"[^"]+"',
        f'\\1"{new_version}"',
        content,
    )
    if old_v.split(".")[:2] != new_version.split(".")[:2]:
        new_content = set_patch_started(
            new_content, "dofus3", ".".join(new_version.split(".")[:2]))
    version_file.write_text(new_content, encoding="utf-8")
    print(f"[version] {old_v} -> {new_version}")
    return new_version


def missing_local_raw(folder: Path) -> list[str]:
    return [name for name in LOCAL_RAW_FILES if not (folder / name).is_file()]


def get_current_version() -> str:
    sys.path.insert(0, str(ROOT))
    import importlib
    if "fashionista_version" in sys.modules:
        importlib.reload(sys.modules["fashionista_version"])
    from fashionista_version import FASHIONISTA_VERSION
    return FASHIONISTA_VERSION


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Full DofusFashionista data pipeline update",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--version", metavar="TAG", help="New version tag (e.g. 3.5.16.20)")
    parser.add_argument("--skip-images", action="store_true", help="Skip all image steps")
    parser.add_argument("--images-only", action="store_true", help="Only run image steps")
    parser.add_argument("--no-resize", action="store_true", help="Skip 60x60 resize step")
    parser.add_argument("--local-raw", metavar="DIR", type=Path,
                        help="Our own client extraction of --version, itemscraper/raw/<version>: the item and "
                             "spell data are read from it instead of dofusdude's release")
    parser.add_argument("--from-client", action="store_true", default=None,
                        help="The default: read the data and the pictures of the version in the files Ankama serves to "
                             "its launcher, nothing asked from dofusdude or DofusDB")
    parser.add_argument("--community-sources", dest="from_client", action="store_false",
                        help="Go back to dofusdude for what the client gives")
    args = parser.parse_args()
    if args.from_client is None:
        args.from_client = not args.local_raw
    if args.from_client:
        if args.local_raw:
            parser.error("--from-client writes its own folder, without --local-raw")
        args.version = args.version or get_current_version()
        args.local_raw = ITEMSCRAPER / "raw" / args.version
        ok, _ = run_step("client/download", [PY, "client_data.py", "--game-version", "dofus3",
                                             "--version", args.version, "--out", str(args.local_raw),
                                             *(["--no-icons"] if args.skip_images else [])], ITEMSCRAPER)
        if not ok:
            parser.exit(1, "client/download failed, nothing imported; --community-sources reads dofusdude instead\n")
    local_raw = args.local_raw.resolve() if args.local_raw else None
    if local_raw:
        if not args.version:
            parser.error("--local-raw needs --version")
        expected = (ITEMSCRAPER / "raw" / args.version).resolve()
        if local_raw != expected:
            parser.error(f"--local-raw must be {expected}: the spell steps read the raw folder of --version")
        missing = missing_local_raw(local_raw)
        if missing:
            parser.error(f"--local-raw {local_raw} lacks {', '.join(missing)}")

    t_total = time.time()
    all_notices: list[str] = []
    failed_steps: list[str] = []

    if args.version:
        version = args.version
    else:
        version = get_current_version()
        print(f"[version] {version}")

    do_data = not args.images_only
    do_images = not args.skip_images

    print(f"\n{'-'*60}")
    print(f"  DofusFashionista update - version {version}")
    flags = []
    if args.images_only: flags.append("images-only")
    if args.skip_images: flags.append("skip-images")
    if args.no_resize: flags.append("no-resize")
    if local_raw: flags.append(f"data read from {local_raw}")
    if flags: print(f"  Flags: {', '.join(flags)}")
    print(f"{'-'*60}")

    def step(label: str, cmd: list, cwd: Path | None = None) -> bool:
        ok, lines = run_step(label, cmd, cwd)
        all_notices.extend(extract_notices(lines))
        if not ok:
            failed_steps.append(label)
        return ok

    if do_data and local_raw:
        step("items/download", [PY, "get_equipments.py", "--mapped-dir", str(local_raw)], cwd=ITEMSCRAPER)
    elif do_data:
        step("items/download",   [PY, "get_equipments.py", "--tag", version],  cwd=ITEMSCRAPER)
        # The equip criteria as the game writes them, and the class names they use
        step("data/download", [
            PY, "-m", "itemscraper.download_raw_data",
            "--tag", version,
            "--filter", "items.json",
            "--filter", "item_sets.json",
            "--filter", "characteristics.json",
            "--filter", "mounts.json",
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
        step("items/transform",  [PY, "get_equipments2.py",
                                  "--raw-dir", str(ITEMSCRAPER / "raw" / version),
                                  "--game-version", "dofus3"], cwd=ITEMSCRAPER)
        step("items/dump",       [PY, "get_equipments3.py",
                                  "--raw-dir", str(ITEMSCRAPER / "raw" / version)], cwd=ITEMSCRAPER)
        step("items/load-db",    [PY, "load_item_db.py"])
        # After load-db, which rebuilds items.db from the dump
        # Retro recipes: itemscraper/store_retro_recipes.py
        step("items/obtainment", [PY, "store_item_obtainment.py"], cwd=ITEMSCRAPER)
        step("mount-looks", [PY, "store_mount_looks.py", "--game-version", "dofus3", "--tag", version],
             cwd=ITEMSCRAPER)
        # Replays item_skins.json, matching from the art takes hours
        step("item-skins", [PY, "store_item_skins.py", "--game-version", "dofus3",
                            "--input", "item_skins.json"], cwd=ITEMSCRAPER)

    if do_images:
        icons = ["--local-icons", str(local_raw / "img" / "item")] if args.from_client else []
        # --game-version defaults to dofus3
        step("item-images", [PY, "get_equipments4.py", *icons, *(["--first-hand"] if icons else [])], cwd=ITEMSCRAPER)
        step("resource-icons", [PY, "download_resource_icons.py", *icons], cwd=ITEMSCRAPER)

    if do_data:
        if not local_raw:
            step("spells/download", [
                PY, "-m", "itemscraper.download_raw_data",
                "--tag", version,
                "--filter", "spell",
                "--filter", "effects.json",
                "--filter", "breeds.json",
                "--filter", "monsters.json",
                "--filter", "subareas.json",
                "--filter", "recipes.json",
                "--filter", "jobs.json",
                "--filter", "skills.json",
                "--filter", "item_types.json",
                "--filter", "en.json",
                "--filter", "fr.json",
                "--filter", "es.json",
                "--filter", "pt.json",
                "--filter", "de.json",
            ])
        step("spells/transform", [
            PY, "-m", "itemscraper.get_spells",
            "--tag", version,
            "--output", "itemscraper/transformed_spells.json",
            "--class-output", "itemscraper/transformed_class_spells.json",
        ])
        # Diffs against the previous archive under raw/, no-op with only one
        step("spells/duplicates", [PY, "-m", "itemscraper.find_duplicated_damage_rows"])
        step("spells/variants", [
            PY, "itemscraper/store_spell_variants.py",
            "--game-version", "dofus3", "--tag", version,
        ])
        step("spells/reference", [
            PY, "itemscraper/store_spell_reference.py",
            "--game-version", "dofus3", "--tag", version,
        ])
        step("stats/starting", [
            PY, "itemscraper/store_starting_stats.py",
            "--game-version", "dofus3", "--tag", version,
        ])
        step("items/weapon-conversions", [
            PY, "itemscraper/store_weapon_conversions.py",
            "--game-version", "dofus3", "--tag", version,
        ])
        step("items/dracorunes", [
            PY, "itemscraper/store_dracorunes.py",
            "--game-version", "dofus3", "--tag", version,
        ])
        step("items/transcendence", [
            PY, "itemscraper/store_transcendence_runes.py",
            "--game-version", "dofus3", "--tag", version,
        ])
        # State names for damage rows, reads the transform
        step("spells/states", [
            PY, "itemscraper/store_spell_states.py",
            "--game-version", "dofus3", "--tag", version,
        ])
        step("spells/constants", [
            PY, "-m", "itemscraper.generate_damage_spells",
            "--class-json", "itemscraper/transformed_class_spells.json",
            "--spells-json", "itemscraper/transformed_spells.json",
            "--constants", "fashionistapulp/fashionistapulp/dofus_constants.py",
            "--tag", version,
        ])
        step("spells/defense", [
            PY, "-m", "itemscraper.generate_defense_spells",
            "--game-version", "dofus3", "--tag", version,
        ])
        step("spells/protections", [
            PY, "-m", "itemscraper.store_item_protections",
            "--game-version", "dofus3", "--tag", version,
        ])
        step("spells/given", [
            PY, "-m", "itemscraper.store_given_spells",
            "--game-version", "dofus3", "--raw-dir", str(ITEMSCRAPER / "raw" / version),
        ])
        step("items/effect-rows", [
            PY, "-m", "itemscraper.store_item_effect_rows",
            "--game-version", "dofus3", "--raw-dir", str(ITEMSCRAPER / "raw" / version),
        ])
        step("spells/summons", [
            PY, "-m", "itemscraper.store_summon_damage",
            "--game-version", "dofus3", "--tag", version,
        ])
        # Item spell tooltips, needs the spell archive and the item db
        step("spells/tooltips", [
            PY, "-m", "itemscraper.store_spell_tooltips",
            "--game-version", "dofus3", "--tag", version,
        ])
        step("spells/modifiers", [
            PY, "-m", "itemscraper.store_spell_modifiers",
            "--game-version", "dofus3", "--tag", version,
        ])
        # Monster drops -> item_drops / monster_names tables, after items/obtainment
        step("drops/transform", [
            PY, "get_monsters.py",
            "--dataset-dir", f"raw/{version}",
            "--output", "transformed_drops.json",
        ], cwd=ITEMSCRAPER)
        step("drops/store", [
            PY, "store_drops.py",
            "--drops", "transformed_drops.json",
            "--game-version", "dofus3",
        ], cwd=ITEMSCRAPER)
        # After drops/store, which creates monster_names
        step("monster-grades", [PY, "store_monster_grades.py",
                                "--game-version", "dofus3", "--tag", version],
             cwd=ITEMSCRAPER)
        step("monster-subareas", [PY, "store_monster_subareas.py",
                                  "--game-version", "dofus3", "--tag", version],
             cwd=ITEMSCRAPER)
        # Its own dump, not the newest under raw/: that one is the beta's.
        step("monster-spells", [PY, "store_monster_spells.py",
                                "--tag", version], cwd=ITEMSCRAPER)
        # Craft professions -> item_craft_jobs / job_names tables ("Crafted by ...").
        step("craftjobs/transform", [
            PY, "get_craft_jobs.py",
            "--dataset-dir", f"raw/{version}",
            "--output", "transformed_craft_jobs.json",
        ], cwd=ITEMSCRAPER)
        step("craftjobs/store", [

            PY, "store_craft_jobs.py",
            "--jobs", "transformed_craft_jobs.json",
            "--game-version", "dofus3",
        ], cwd=ITEMSCRAPER)

    # Manual fixes last, so they survive whatever the stores rebuilt.
    step("items/corrections", [
        PY, "store_item_corrections.py", "--game-version", "dofus3",
    ], cwd=ITEMSCRAPER)

    # Runtime-translated strings (item types, stats...) for makemessages
    step("dynamic-translations", [PY, "generate_dynamic_translations.py"], cwd=ITEMSCRAPER)

    if do_images:
        # Read from monster_names, which the drops and monster steps above write
        client_dir = ["--client-dir", str(local_raw)] if args.from_client else []
        step("monster-images", [PY, "download_monster_images.py", *client_dir], cwd=ITEMSCRAPER)
        # 'class': shared icon dir for dofus2, retro and touch, pages list every class spell
        step("spell-images", [
            PY, "-m", "itemscraper.download_spell_images",
            "--version", version,
            "--size", "96",
            "--scope", "class",
            "--prune",
        ])

    if do_images and not args.no_resize:
        step("resize", [PY, "resize_images.py"])

    if do_data:
        manage = [PY, "manage.py"]
        manage_settings = (["--settings=fashionsite.settings_test"]
                           if TEST_SETTINGS.exists() else [])
        step("elements/defaults", [*manage, "store_default_elements", "--game-version", "dofus3",
                                   *manage_settings], cwd=ROOT / "fashionsite")
        if TEST_SETTINGS.exists():
            os.environ[GOLDEN_FLAG] = "1"
            try:
                step("presets/golden", [*manage, "test", GOLDEN_TESTS, *manage_settings,
                                        "--noinput", "--parallel", "1"], cwd=ROOT / "fashionsite")
            finally:
                os.environ.pop(GOLDEN_FLAG, None)
        else:
            print(f"\n[presets/golden] not run: no {TEST_SETTINGS.name}; regenerate with "
                  f"{GOLDEN_FLAG}=1 manage.py test {GOLDEN_TESTS}")

    # Flags tables that lost rows and items whose id moved
    step("verify/rebuild", [PY, "check_rebuild.py", "--only", "dofus3"],
         cwd=ITEMSCRAPER)

    elapsed = time.time() - t_total
    print(f"\n{'='*60}")
    print(f"  Update complete - {elapsed:.0f}s")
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
        set_version(version)


if __name__ == "__main__":
    main()
