#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, MutableMapping, Optional, Sequence, Tuple

try:
    from .default_damage_spells import DefaultSpellSpec, DEFAULT_DAMAGE_SPELL_SPECS
except ImportError:
    from default_damage_spells import DefaultSpellSpec, DEFAULT_DAMAGE_SPELL_SPECS

LANGUAGES: Sequence[str] = ("en", "fr", "es", "pt", "de")
RAW_ROOT = Path("itemscraper/raw")
DEFAULT_OUTPUT = Path("itemscraper/transformed_spells.json")
DEFAULT_NAMES_OUTPUT = Path("itemscraper/transformed_spell_names.json")
DATA_FILES = (
    "spells.json",
    "spell_levels.json",
    "spell_types.json",
    "spell_variants.json",
    "effects.json",
)

ELEMENT_ID_TO_TOKEN = {
    0: "NEUTRAL",
    1: "EARTH",
    2: "FIRE",
    3: "WATER",
    4: "AIR",
}
BEST_ELEMENT_DESCRIPTION_TOKENS = ("best-element", "best element")
BEST_ELEMENT_TOKENS = ("EARTH", "FIRE", "WATER", "AIR")

# "A,*E3531": the row lands only with state 3531, "*e3531" only without; star optional
STATE_IN_TARGET_MASK = re.compile(r"\b\*?[eE]\d+\b")

ZONE_SIGNATURE_KEYS = ("shape", "param1", "param2")

STACK_CONTROLLER_EFFECT_IDS = {792, 1160}
SUMMON_STACK_PATTERN = re.compile(r"each of the caster's .*summon", re.IGNORECASE)

# dice min names the placed spell (a bomb monster for 1008), dice max its grade
PLACED_BY_EFFECT = {
    400: ("trap", "trap"),
    401: ("glyph", "turn_begin"),
    402: ("glyph", "turn_end"),
    1165: ("glyph", "glyph"),
    1091: ("glyph", "aura"),
    1008: ("bomb", "bomb"),
}
BOMB_EFFECT_ID = 1008
# Damage that waits for something (an enemy, a detonation, a state); the rest is only late
PLACED_WAITS = frozenset(("trap", "bomb", "glyph", "aura", "state"))
CAST_EFFECT_IDS = frozenset((792, 1160, 2794, 2960))
PREVIEW_MARK_EFFECT_ID = 4074
TOOLTIP_FLAG = 1
CLIENT_ONLY_FLAG = 16
SUMMON_STACK_CAP = 10
STACKABLE_TIMES_PATTERN = re.compile(r"stackable\s*(?:up to\s*)?(\d+)", re.IGNORECASE)

# "#2% of the caster's HP" (Dofus 2: "attacker's"), its missing or eroded HP, the target's
HP_SHARE_PATTERN = re.compile(
    r"#2%\s+of\s+(?:the\s+)?(middle\s+of\s+the\s+)?(caster|attacker|target)'s\s+"
    r"(missing\s+|eroded\s+)?HP\b", re.IGNORECASE)
_SPRITE_TAG = re.compile(r"<sprite[^>]*>")
# Dofus 3 words 672 "of the middle of the caster's HP"; the 2.73 client words it like 89
MIDDLE_OF_CASTER_HP_EFFECT_ID = 672


def hp_share_of(metadata: Optional[Mapping[str, Any]],
                effect_id: Optional[int] = None) -> Optional[str]:
    """caster_hp, caster_missing_hp, target_eroded_hp... for a hit of a share of a life, else None."""
    if not metadata or metadata.get("category") != 2:
        return None
    text = _SPRITE_TAG.sub("", (metadata.get("description") or {}).get("en") or "")
    match = HP_SHARE_PATTERN.search(text)
    if not match:
        return None
    whose = "target" if match.group(2).lower() == "target" else "caster"
    what = (match.group(3) or "").strip().lower() or ("middle" if match.group(1) else "")
    if effect_id == MIDDLE_OF_CASTER_HP_EFFECT_ID and whose == "caster" and not what:
        what = "middle"
    return "%s_%shp" % (whose, what + "_" if what else "")


def _zone_signature(zone: Optional[Mapping[str, Any]]) -> str:
    if not zone:
        return ""
    return ",".join(str(zone.get(key)) for key in ZONE_SIGNATURE_KEYS)


def _client_only(effect: Mapping[str, Any]) -> bool:
    return bool((effect.get("flags") or 0) & CLIENT_ONLY_FLAG)


def _hit_signature(effect: Mapping[str, Any]) -> tuple:
    dice = effect.get("dice") or {}
    return (effect.get("effect_id"), dice.get("min"), dice.get("max"),
            effect.get("target_mask"), _zone_signature(effect.get("zone")))


def _unwrap_array(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, dict) and "Array" in value:
        array_value = value.get("Array")
        return list(array_value or [])
    if isinstance(value, list):
        return value
    return [value]


def effect_id_of(effect: Mapping[str, Any]) -> int:
    """EffectData id of an effect instance, filed under actionId or effectId depending on the dump."""
    effect_id = effect.get("actionId", effect.get("effectId"))
    if not effect_id:
        raise ValueError(f"Effect instance of spell {effect.get('spellId')} without an effect id: "
                         f"{', '.join(sorted(effect))}")
    return int(effect_id)


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


#: Elemental damage and elemental steals
_ELEMENT_EFFECT_IDS = frozenset(range(91, 101))


def _collapse_element_variants(levels: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge grades that are one element each at the same level (Ebony Dofus) into one."""
    if len(levels) < 2:
        return levels
    if len({level.get("min_player_level") for level in levels}) != 1:
        return levels

    elements: List[Any] = []
    shared: Optional[tuple] = None
    for level in levels:
        if level.get("critical_effects"):
            return levels
        effects = level.get("effects") or []
        rows = [effect for effect in effects
                if (effect.get("effect_id") or 0) in _ELEMENT_EFFECT_IDS]
        if len(rows) != 1:
            return levels
        rest = tuple(sorted(effect.get("effect_id") for effect in effects
                            if (effect.get("effect_id") or 0)
                            not in _ELEMENT_EFFECT_IDS))
        if shared is None:
            shared = rest
        elif rest != shared:
            return levels
        elements.append(rows[0])
    if len(set(id(row) for row in elements)) != len(elements):
        return levels
    if len({row.get("effect_id") for row in elements}) != len(elements):
        return levels

    merged = dict(levels[0])
    kept = [effect for effect in (levels[0].get("effects") or [])
            if (effect.get("effect_id") or 0) not in _ELEMENT_EFFECT_IDS]
    merged["effects"] = kept + elements
    return [merged]


def _load_datacenter_table(path: Path) -> Dict[int, Dict[str, Any]]:
    data = _load_json(path)
    # Dofus 3 dumps are Unity-serialised, Dofus 2 ones a plain list of records
    if isinstance(data, list):
        return {int(record["id"]): record
                for record in data if record.get("id") is not None}
    refs = {ref["rid"]: ref["data"] for ref in data.get("references", {}).get("RefIds", [])}
    keys = data.get("objectsById", {}).get("m_keys", {}).get("Array", [])
    values = data.get("objectsById", {}).get("m_values", {}).get("Array", [])
    table: Dict[int, Dict[str, Any]] = {}
    if keys and values:
        for key, value in zip(keys, values):
            record = refs.get(value.get("rid")) if isinstance(value, dict) else None
            if record is None:
                continue
            table[int(key)] = record
        return table

    # Some tables omit objectsById; fall back to the ids embedded in the records.
    for record in refs.values():
        record_id = record.get("id")
        if record_id is None:
            continue
        table[int(record_id)] = record
    return table


def _load_translations(root: Path, languages: Sequence[str]) -> Dict[str, Dict[str, str]]:
    translations: Dict[str, Dict[str, str]] = {}
    for lang in languages:
        path = root / f"{lang}.json"
        if not path.exists():
            raise FileNotFoundError(f"Missing localisation file: {path}")
        data = _load_json(path)
        # Dofus 3 files their strings under "entries", Dofus 2 under "texts".
        entries = data.get("entries")
        if entries is None:
            entries = data.get("texts")
        if not isinstance(entries, Mapping):
            raise ValueError(f"Unexpected language payload format in {path}")
        translations[lang] = {str(key): value for key, value in entries.items()}
    return translations


def _convert_zone(zone: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    if not zone:
        return None
    converted = {k: v for k, v in zone.items() if k not in {"cellIds"}}
    cell_ids = zone.get("cellIds")
    if cell_ids is not None:
        converted["cell_ids"] = _unwrap_array(cell_ids)
    return converted


def _zone_from_text(raw: Optional[str]) -> Optional[Dict[str, int]]:
    if not raw:
        return None
    sizes = [int(part) if part.isdigit() else 0 for part in raw[1:].split(",")] + [0, 0]
    return {"shape": ord(raw[0]), "param1": sizes[0], "param2": sizes[1]}


def _convert_preview_zones(node: Any) -> List[Dict[str, Any]]:
    zones: List[Dict[str, Any]] = []
    for preview in _unwrap_array(node):
        zones.append(
            {
                "id": preview.get("id"),
                "hidden": bool(preview.get("isPreviewZoneHidden")),
                "caster_mask": preview.get("casterMask"),
                "activation_mask": preview.get("activationMask"),
                "display_zone": _convert_zone(preview.get("displayZoneDescr")),
                "activation_zone": _convert_zone(preview.get("activationZoneDescr")),
            }
        )
    return zones


def _convert_script_usages(node: Any) -> List[Dict[str, Any]]:
    usages: List[Dict[str, Any]] = []
    for usage in _unwrap_array(node):
        usages.append(
            {
                "id": usage.get("id"),
                "order": usage.get("order"),
                "script_id": usage.get("scriptId"),
                "criterion": usage.get("criterion"),
                "caster_mask": usage.get("casterMask"),
                "target_mask": usage.get("targetMask"),
                "target_zone": usage.get("targetZone"),
                "activation_mask": usage.get("activationMask"),
                "activation_zone": usage.get("activationZone"),
                "random": usage.get("random"),
                "random_group": usage.get("randomGroup"),
                "sequence_group": usage.get("sequenceGroup"),
                "spell_level_ids": _unwrap_array(usage.get("spellLevels")),
                "target_treated_as_caster": bool(usage.get("isTargetTreatedAsCaster")),
                "targets_affected_concurrently": bool(usage.get("areTargetsAffectedConcurrently")),
            }
        )
    return usages


@dataclass
class VariantLink:
    variant_id: int
    breed_id: int
    spell_ids: List[int]


class SpellTransformer:
    def __init__(self, dataset_dir: Path, output_path: Path, languages: Sequence[str] = LANGUAGES) -> None:
        self.dataset_dir = dataset_dir
        self.output_path = output_path
        self.languages = tuple(languages)
        self.translations = _load_translations(dataset_dir, self.languages)

        missing_files = [name for name in DATA_FILES if not (dataset_dir / name).exists()]
        if missing_files:
            raise FileNotFoundError(f"Missing required datacenter files in {dataset_dir}: {', '.join(missing_files)}")
        self.spells = _load_datacenter_table(dataset_dir / "spells.json")
        self.spell_levels = _load_datacenter_table(dataset_dir / "spell_levels.json")
        self.spell_types = _load_datacenter_table(dataset_dir / "spell_types.json")
        self.effects = _load_datacenter_table(dataset_dir / "effects.json")
        self.variants = _load_datacenter_table(dataset_dir / "spell_variants.json")
        self.variant_lookup = self._build_variant_lookup()
        self.bomb_spells = self._load_bomb_table()
        self.bomb_instant_spells = self._load_bomb_table("instantSpellId")
        self._levels_cache: Dict[int, List[Dict[str, Any]]] = {}
        self.missing_levels: Dict[int, List[int]] = {}
        self.missing_effects: Dict[int, List[int]] = {}
        self._breeds: Optional[Dict[int, Dict[str, Any]]] = None
        self._breed_names: Optional[Dict[int, Dict[str, Optional[str]]]] = None
        self._breed_books: Dict[int, set] = {}
        self._variant_owners: Dict[int, int] = {}
        self.spell_entries_by_id: Dict[int, Dict[str, Any]] = {}

    def _load_bomb_table(self, field: str = "explodSpellId") -> Dict[int, int]:
        path = self.dataset_dir / "bomb_spells.json"
        if not path.exists():
            return {}
        return {int(monster_id): int(record.get(field) or 0)
                for monster_id, record in _load_datacenter_table(path).items()}

    def _build_variant_lookup(self) -> Dict[int, VariantLink]:
        lookup: Dict[int, VariantLink] = {}
        for variant in self.variants.values():
            spell_ids = [int(sid) for sid in _unwrap_array(variant.get("spellIds"))]
            link = VariantLink(
                variant_id=int(variant.get("id", 0)),
                breed_id=int(variant.get("breedId", 0)),
                spell_ids=spell_ids,
            )
            for spell_id in spell_ids:
                lookup[spell_id] = link
        return lookup

    def _localized_map(self, text_id: Any) -> Optional[Dict[str, Optional[str]]]:
        if text_id in (None, "", 0, "0"):
            return None
        text_id_str = str(text_id)
        values: Dict[str, Optional[str]] = {}
        has_value = False
        for lang in self.languages:
            lang_map = self.translations.get(lang, {})
            value = lang_map.get(text_id_str)
            values[lang] = value
            if value:
                has_value = True
        return values if has_value else None

    def _assign_localized_fields(self, target: MutableMapping[str, Any], prefix: str, text_id: Any) -> None:
        localized = self._localized_map(text_id)
        if not localized:
            return
        for lang in self.languages:
            target[f"{prefix}_{lang}"] = localized.get(lang)

    def _convert_effect_metadata(self, effect_id: int) -> Optional[Dict[str, Any]]:
        meta = self.effects.get(effect_id)
        if not meta:
            return None
        block: Dict[str, Any] = {
            "icon_id": meta.get("iconId"),
            "category": meta.get("category"),
            "characteristic": meta.get("characteristic"),
            "bonus_type": meta.get("bonusType"),
            "element_id": meta.get("elementId"),
            "is_percent": meta.get("isInPercent"),
            "use_dice": meta.get("useDice"),
            "show_in_tooltip": meta.get("showInTooltip"),
            "effect_priority": meta.get("effectPriority"),
            "effect_power_rate": meta.get("effectPowerRate"),
        }
        description = self._localized_map(meta.get("descriptionId"))
        if description:
            block["description"] = description
        theoretical = self._localized_map(meta.get("theoreticalDescriptionId"))
        if theoretical:
            block["theoretical_description"] = theoretical
        action_filters = _unwrap_array(meta.get("actionFiltersId"))
        if action_filters:
            block["action_filters"] = action_filters
        return {k: v for k, v in block.items() if v not in (None, [])}

    def _convert_effect(self, effect: Mapping[str, Any]) -> Dict[str, Any]:
        effect_id = effect_id_of(effect)
        converted: Dict[str, Any] = {
            "effect_uid": effect.get("effectUid"),
            "effect_id": effect_id,
            "base_effect_id": effect.get("baseEffectId"),
            "order": effect.get("order"),
            "group": effect.get("group"),
            "spell_id": effect.get("spellId"),
            "target_id": effect.get("targetId"),
            "target_mask": effect.get("targetMask"),
            "duration": effect.get("duration"),
            "random": effect.get("random"),
            "modificator": effect.get("modificator"),
            "dispellable": effect.get("dispellable"),
            "delay": effect.get("delay"),
            "triggers": effect.get("triggers"),
            "effect_element": effect.get("effectElement"),
            "effect_trigger_duration": effect.get("effectTriggerDuration"),
            "value": effect.get("value"),
            "dice": {
                "min": effect.get("diceNum"),
                "max": effect.get("diceSide"),
            },
            "display_zero": effect.get("displayZero"),
            "zone": _convert_zone(effect.get("zoneDescr") or _zone_from_text(effect.get("rawZone"))),
            "flags": effect.get("m_flags"),
        }
        metadata = self._convert_effect_metadata(effect_id)
        if metadata:
            converted["effect_metadata"] = metadata
        else:
            self.missing_effects.setdefault(effect_id, []).append(effect.get("spellId"))
        return converted

    def _convert_effects(self, node: Any) -> List[Dict[str, Any]]:
        return [self._convert_effect(effect) for effect in _unwrap_array(node)]

    def _convert_spell_level(self, level: Mapping[str, Any]) -> Dict[str, Any]:
        return {
            "level_id": level.get("id"),
            "spell_id": level.get("spellId"),
            "grade": level.get("grade"),
            "spell_breed": level.get("spellBreed"),
            "ap_cost": level.get("apCost"),
            "range": {
                "min": level.get("minRange"),
                "max": level.get("range"),
            },
            "critical_hit_probability": level.get("criticalHitProbability"),
            "max_stack": level.get("maxStack"),
            "max_cast_per_turn": level.get("maxCastPerTurn"),
            "max_cast_per_target": level.get("maxCastPerTarget"),
            "min_cast_interval": level.get("minCastInterval"),
            "initial_cooldown": level.get("initialCooldown"),
            "global_cooldown": level.get("globalCooldown"),
            "min_player_level": level.get("minPlayerLevel"),
            "states_criterion": level.get("statesCriterion"),
            "effects": self._convert_effects(level.get("effects")),
            "critical_effects": self._convert_effects(level.get("criticalEffect")),
            "preview_zones": _convert_preview_zones(level.get("previewZones")),
            "flags": level.get("m_flags"),
        }

    def _spell_levels(self, spell: Mapping[str, Any]) -> List[Dict[str, Any]]:
        converted_levels: List[Dict[str, Any]] = []
        for level_id in _unwrap_array(spell.get("spellLevels")):
            level_data = self.spell_levels.get(int(level_id))
            if not level_data:
                self.missing_levels.setdefault(int(level_id), []).append(spell.get("id"))
                continue
            converted_levels.append(self._convert_spell_level(level_data))
        converted_levels.sort(key=lambda lvl: (lvl.get("grade") or 0, lvl.get("level_id") or 0))
        return _collapse_element_variants(converted_levels)

    def _type_names(self, type_id: Any) -> Dict[str, Any]:
        names: Dict[str, Any] = {"type_id": type_id}
        type_entry = self.spell_types.get(int(type_id)) if type_id is not None else None
        if type_entry:
            self._assign_localized_fields(names, "type_name", type_entry.get("longNameId"))
            self._assign_localized_fields(names, "type_short_name", type_entry.get("shortNameId"))
        return names

    def _variant_block(self, spell_id: int) -> Optional[Dict[str, Any]]:
        variant = self.variant_lookup.get(spell_id)
        if not variant:
            return None
        return {
            "variant_id": variant.variant_id,
            "breed_id": variant.breed_id,
            "spell_ids": variant.spell_ids,
        }

    @staticmethod
    def _format_range(dice: Optional[Mapping[str, Any]]) -> Optional[str]:
        if not dice:
            return None
        min_val = dice.get("min")
        max_val = dice.get("max")
        if min_val is None or max_val is None:
            return None
        if min_val == max_val:
            return str(min_val)
        # A zero maximum is no maximum: Ankama's template drops the "to #2"
        if max_val == 0:
            return str(min_val)
        return f"{min_val}-{max_val}"

    def _collect_damage_rows(self, levels: Sequence[Mapping[str, Any]],
                             critical: bool,
                             copies: frozenset = frozenset()) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        key_to_idx: Dict[tuple, int] = {}
        level_count = len(levels)
        best_element_group_counter = 0
        for level_idx, level in enumerate(levels):
            effects = level["critical_effects" if critical else "effects"]
            for effect in effects:
                metadata = effect.get("effect_metadata")
                if not metadata or metadata.get("category") != 2:
                    continue
                if hp_share_of(metadata):
                    continue
                if _client_only(effect) and (
                        not (effect.get("flags") or 0) & TOOLTIP_FLAG
                        or _hit_signature(effect) in copies):
                    continue
                dice = self._format_range(effect.get("dice"))
                if not dice:
                    continue
                desc_en = (metadata.get("description") or {}).get("en", "")
                desc_lower = desc_en.lower()
                steals = "steal" in desc_lower
                heals_flag = "heal" in desc_lower
                element_token = ELEMENT_ID_TO_TOKEN.get(effect.get("effect_element"))

                # A state in the target mask gates the row (Schnaps: sober or drunk)
                state = STATE_IN_TARGET_MASK.findall(
                    str(effect.get("target_mask") or ""))
                state_group = ",".join(sorted(state)) if state else None

                # Mask plus zone is the case: one row per case, a cast lands one
                situation = "%s|%s" % (
                    effect.get("target_mask") or "",
                    _zone_signature(effect.get("zone")),
                )

                def _register_row(token: str, *, best_group: Optional[str] = None) -> None:
                    key = (effect.get("order"), token, steals, heals_flag)
                    idx = key_to_idx.get(key)
                    if idx is None:
                        idx = len(rows)
                        key_to_idx[key] = idx
                        row = {
                            "element": token,
                            "steals": steals,
                            "heals": heals_flag,
                            "ranges": [None] * level_count,
                        }
                        if best_group is not None:
                            row["best_element_group"] = best_group
                        if state_group is not None:
                            row["state_group"] = state_group
                        # "I" is on cast; PD|XPD is pushback, TE end of turn
                        row["triggers"] = effect.get("triggers")
                        row["situation"] = situation
                        rows.append(row)
                    else:
                        row = rows[idx]
                        if best_group is not None and "best_element_group" not in row:
                            row["best_element_group"] = best_group
                        if state_group is not None and "state_group" not in row:
                            row["state_group"] = state_group
                    rows[idx]["ranges"][level_idx] = dice

                is_best_element = False
                if not element_token and desc_lower:
                    if any(token in desc_lower for token in BEST_ELEMENT_DESCRIPTION_TOKENS):
                        is_best_element = True
                if is_best_element:
                    group_id = f"best-element-{best_element_group_counter}"
                    best_element_group_counter += 1
                    for token in BEST_ELEMENT_TOKENS:
                        _register_row(token, best_group=group_id)
                    continue
                if not element_token:
                    continue
                _register_row(element_token)

        rows = self._merge_rows_ankama_renumbered(rows)

        spell_id = levels[0].get("spell_id") if levels else None
        class_ranks = (len({level.get("min_player_level") for level in levels}) > 1
                       and (any(_is_player_breed(level.get("spell_breed")) for level in levels)
                            or spell_id in self.variant_lookup))
        for row in rows:
            last_value: Optional[str] = None
            for i, value in enumerate(row["ranges"]):
                if value is None:
                    if (last_value and class_ranks and not row["heals"]
                            and (row["triggers"] or "I") == "I"):
                        kind = "critical" if critical else "normal"
                        grade = levels[i].get("grade") or i + 1
                        print(f"Warning: class spell {spell_id} grade {grade} lost a {kind} "
                              f"{row['element']} hit. Check the carried value {last_value}.")
                    row["ranges"][i] = last_value or "0-0"
                else:
                    last_value = value
        return rows

    @staticmethod
    def _merge_rows_ankama_renumbered(
            rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Merge a hit split in two rows because Ankama renumbers `order` between grades."""
        merged: List[Dict[str, Any]] = []
        seen: List[tuple] = []
        for row in rows:
            # A best-element hit renumbered between grades is one hit too
            signature = (row.get("element"), row.get("steals"),
                         row.get("heals"), row.get("triggers"),
                         row.get("situation"), row.get("state_group"),
                         row.get("best_element_group") is not None)
            filled = {i for i, value in enumerate(row["ranges"])
                      if value is not None}
            for position, (other_signature, other_filled) in enumerate(seen):
                if other_signature != signature or (other_filled & filled):
                    continue
                for i in filled:
                    merged[position]["ranges"][i] = row["ranges"][i]
                seen[position] = (other_signature, other_filled | filled)
                break
            else:
                merged.append(row)
                seen.append((signature, filled))
        return merged

    def _infer_stack_cap(self, spell_entry: Mapping[str, Any]) -> Optional[int]:
        descriptions: List[str] = []
        for lang in self.languages:
            text = spell_entry.get(f"description_{lang}")
            if text:
                descriptions.append(str(text).lower())
        description_en = (spell_entry.get("description_en") or "").lower()
        if description_en:
            descriptions.insert(0, description_en)
        for text in descriptions:
            match = STACKABLE_TIMES_PATTERN.search(text)
            if match:
                try:
                    cap = int(match.group(1))
                except ValueError:
                    cap = None
                if cap and cap > 0:
                    return cap
        for text in descriptions:
            if text and SUMMON_STACK_PATTERN.search(text):
                return SUMMON_STACK_CAP
        return None

    def _placed_child(self, effect: Mapping[str, Any]) -> Optional[Tuple[int, int]]:
        """(spell id, grade) of the thing a placing effect puts down, or None."""
        if effect.get("effect_id") not in PLACED_BY_EFFECT:
            return None
        dice = effect.get("dice") or {}
        target, grade = dice.get("min"), dice.get("max")
        if effect.get("effect_id") == BOMB_EFFECT_ID:
            target = self.bomb_spells.get(target)
        if not target or target not in self.spells:
            return None
        return int(target), int(grade or 0)

    def _instant_bomb_hit(self, effect: Mapping[str, Any]) -> Optional[Tuple[int, int]]:
        """(spell id, grade) a bomb cast straight on an enemy lands in place of the bomb, or None."""
        if effect.get("effect_id") != BOMB_EFFECT_ID:
            return None
        letters = {token for token in str(effect.get("target_mask") or "").split(",")
                   if token and not token.startswith("*")}
        if "A" not in letters:
            return None
        dice = effect.get("dice") or {}
        target = self.bomb_instant_spells.get(dice.get("min"))
        if not target or target not in self.spells:
            return None
        return int(target), int(dice.get("max") or 0)

    def _instant_bomb_rows(self, levels: Sequence[Mapping[str, Any]]
                           ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Rows of the hit each level lands when the bomb is cast on an enemy, normal then critical."""
        synthetic = []
        for level in levels:
            effects: List[Mapping[str, Any]] = []
            critical_effects: List[Mapping[str, Any]] = []
            for effect in level.get("effects") or []:
                child = self._instant_bomb_hit(effect)
                if child is None:
                    continue
                by_grade = {lvl.get("grade"): lvl for lvl in self._levels_of(child[0])}
                child_level = by_grade.get(child[1]) or {}
                effects.extend(child_level.get("effects") or [])
                critical_effects.extend(child_level.get("critical_effects") or [])
            synthetic.append({"effects": effects, "critical_effects": critical_effects})
        if not any(level["effects"] or level["critical_effects"] for level in synthetic):
            return [], []
        return (self._collect_damage_rows(synthetic, critical=False),
                self._collect_damage_rows(synthetic, critical=True))

    def _previewed_spell(self, effect: Mapping[str, Any]) -> Optional[Tuple[int, int]]:
        """(spell id, grade) a preview mark shows, or None."""
        if effect.get("effect_id") != PREVIEW_MARK_EFFECT_ID:
            return None
        dice = effect.get("dice") or {}
        target, grade = dice.get("min"), dice.get("max")
        if not target or not grade or target not in self.spells:
            return None
        return int(target), int(grade)

    def _levels_of(self, spell_id: int) -> List[Dict[str, Any]]:
        levels = self._levels_cache.get(spell_id)
        if levels is None:
            levels = self._spell_levels(self.spells[spell_id])
            self._levels_cache[spell_id] = levels
        return levels

    def _cast_grades(self, level: Mapping[str, Any],
                     spell_id: Any = None) -> List[Tuple[Mapping[str, Any], int]]:
        """(grade, delay) of each cast the level makes, of spell_id or of any spell."""
        out: List[Tuple[Mapping[str, Any], int]] = []
        for effect in level.get("effects") or []:
            dice = effect.get("dice") or {}
            target = dice.get("min")
            if (effect.get("effect_id") not in CAST_EFFECT_IDS or target not in self.spells
                    or (spell_id is not None and target != spell_id)):
                continue
            by_grade = {lvl.get("grade"): lvl for lvl in self._levels_of(target)}
            grade = by_grade.get(dice.get("max"))
            if grade is not None:
                out.append((grade, int(effect.get("delay") or 0)))
        return out

    def _hits_cast_by(self, levels: Sequence[Mapping[str, Any]], spell_id: Any,
                      key: str) -> frozenset:
        """What the grades of spell_id these levels cast land, which a tooltip copy repeats."""
        return frozenset(
            _hit_signature(hit)
            for level in levels
            for grade, _delay in self._cast_grades(level, spell_id)
            for hit in grade.get(key) or []
            if not _client_only(hit))

    def _previewed_late_rows(
        self, levels: Sequence[Mapping[str, Any]],
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Rows of what a cast with a delay lands, when a client-only copy previews it."""
        synthetic = [{"effects": [], "critical_effects": []} for _level in levels]
        delay = 0
        for level_idx, level in enumerate(levels):
            shown = list(level.get("effects") or [])
            for effect in level.get("effects") or []:
                child = self._placed_child(effect) or self._previewed_spell(effect)
                if child is not None:
                    by_grade = {lvl.get("grade"): lvl for lvl in self._levels_of(child[0])}
                    shown.extend((by_grade.get(child[1]) or {}).get("effects") or [])
            previews = {_hit_signature(effect) for effect in shown if _client_only(effect)}
            for grade, cast_delay in self._cast_grades(level):
                hits = [hit for hit in grade.get("effects") or [] if not _client_only(hit)]
                if cast_delay <= 0 or not previews & {_hit_signature(hit) for hit in hits}:
                    continue
                synthetic[level_idx]["effects"].extend(hits)
                synthetic[level_idx]["critical_effects"].extend(
                    hit for hit in grade.get("critical_effects") or [] if not _client_only(hit))
                delay = max(delay, cast_delay)
        if not delay:
            return [], []
        normal = self._collect_damage_rows(synthetic, critical=False)
        critical = self._collect_damage_rows(synthetic, critical=True)
        for row in normal + critical:
            row["delay"] = delay
        return normal, critical

    def _placed_blocks(self, levels: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
        """One block per placed thing, its rows read at the grade each parent level places."""
        placements: Dict[Tuple[int, int], List[Optional[int]]] = {}
        gated: Dict[Tuple[int, int], set] = {}
        for level_idx, level in enumerate(levels):
            for effect in level.get("effects") or []:
                child = self._placed_child(effect)
                if child is None:
                    continue
                key = (int(effect.get("effect_id")), child[0])
                grades = placements.setdefault(key, [None] * len(levels))
                if grades[level_idx] is None:
                    grades[level_idx] = child[1]
                # A placement the spell only makes in a state waits for that state
                state = STATE_IN_TARGET_MASK.findall(str(effect.get("target_mask") or ""))
                if state:
                    gated.setdefault(key, set()).add(",".join(sorted(state)))

        blocks: List[Dict[str, Any]] = []
        for (effect_id, child_id), grades in placements.items():
            by_grade = {lvl.get("grade"): lvl for lvl in self._levels_of(child_id)}
            synthetic = []
            for grade in grades:
                child_level = by_grade.get(grade) if grade is not None else None
                synthetic.append({
                    "effects": (child_level or {}).get("effects") or [],
                    "critical_effects": (child_level or {}).get("critical_effects") or [],
                })
            normal = self._collect_damage_rows(
                synthetic, critical=False,
                copies=self._hits_cast_by(levels, child_id, "effects"))
            if not normal:
                continue
            kind, when = PLACED_BY_EFFECT[effect_id]
            states = gated.get((effect_id, child_id))
            if states:
                when = "state"
            placed: Dict[str, Any] = {"kind": kind, "effect_id": effect_id, "spell_id": child_id}
            placed["waits" if when in PLACED_WAITS else "lands"] = when
            # One gate for every grade can be named; a gate per grade cannot
            if states and len(states) == 1:
                placed["state_group"] = next(iter(states))
            critical = self._collect_damage_rows(
                synthetic, critical=True,
                copies=self._hits_cast_by(levels, child_id, "critical_effects"))
            for row in normal + critical:
                row["placed"] = dict(placed)
            block = dict(placed)
            block["grades"] = grades
            block["names"] = self._localized_map(self.spells[child_id].get("nameId")) or {}
            block["normal"] = normal
            block["critical"] = critical
            blocks.append(block)
        return blocks

    def _build_damage_templates(
        self,
        levels: Sequence[Mapping[str, Any]],
        stack_cap_override: Optional[int] = None,
        placed: Optional[Sequence[Mapping[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        spell_id = levels[0].get("spell_id") if levels else None
        normal = self._collect_damage_rows(
            levels, critical=False, copies=self._hits_cast_by(levels, spell_id, "effects"))
        critical = self._collect_damage_rows(
            levels, critical=True,
            copies=self._hits_cast_by(levels, spell_id, "critical_effects"))
        instant_normal, instant_critical = self._instant_bomb_rows(levels)
        normal += instant_normal
        critical += instant_critical
        late_normal, late_critical = self._previewed_late_rows(levels)
        normal += late_normal
        critical += late_critical
        if not normal and not critical and not placed:
            return None
        template: Dict[str, Any] = {
            "levels": [lvl.get("min_player_level") for lvl in levels],
            "normal": normal,
            "critical": critical,
        }
        if normal or critical:
            stackable = self._extract_stackable_damage(
                levels,
                stack_cap_override=stack_cap_override,
            )
            if stackable:
                template["stackable_damage"] = stackable
        if placed:
            template["placed"] = list(placed)
        return template

    def _extract_stackable_damage(
        self,
        levels: Sequence[Mapping[str, Any]],
        *,
        stack_cap_override: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        has_controller = False
        per_stack: List[Optional[int]] = []
        max_stacks: List[Optional[int]] = []
        for level in levels:
            effects = level.get("effects") or []
            if not has_controller and any(effect.get("effect_id") in STACK_CONTROLLER_EFFECT_IDS for effect in effects):
                has_controller = True
            boosted = {level.get("spell_id")} | {
                (effect.get("dice") or {}).get("min") for effect in effects
                if effect.get("effect_id") in CAST_EFFECT_IDS}
            boost = next((effect for effect in effects if effect.get("effect_id") == 293
                          and (effect.get("dice") or {}).get("min") in boosted), None)
            if boost:
                try:
                    per_stack.append(int(boost.get("value") or 0))
                except (TypeError, ValueError):
                    per_stack.append(0)
                zone = boost.get("zone") or {}
                max_apply = zone.get("maxDamageDecreaseApplyCount")
                if stack_cap_override is not None:
                    max_stacks.append(stack_cap_override)
                elif max_apply is not None:
                    try:
                        max_stacks.append(int(max_apply))
                    except (TypeError, ValueError):
                        max_stacks.append(None)
                else:
                    max_stacks.append(None)
            else:
                per_stack.append(None)
                max_stacks.append(None)
        if not (has_controller or stack_cap_override is not None) or not any(value for value in per_stack if value):
            return None
        return {
            "per_stack": per_stack,
            "max_stacks": max_stacks,
        }

    def _attach_variant_links(self, entries_by_id: Mapping[int, Dict[str, Any]]) -> None:
        for spell_id, entry in entries_by_id.items():
            variant = self.variant_lookup.get(spell_id)
            if not variant or len(variant.spell_ids) <= 1:
                continue
            try:
                position = variant.spell_ids.index(spell_id) + 1
            except ValueError:
                continue
            linked = []
            for sid in variant.spell_ids:
                if sid == spell_id:
                    continue
                target_entry = entries_by_id.get(sid)
                if target_entry:
                    names = {lang: target_entry.get(f"name_{lang}") for lang in self.languages}
                else:
                    names = self._localized_map(self.spells.get(sid, {}).get("nameId")) or {}
                linked.append({"ankama_id": sid, "names": names})

            entry["variant_link"] = {
                "variant_id": variant.variant_id,
                "position": position,
                "count": len(variant.spell_ids),
                "linked_spells": linked,
            }

    def build(self) -> List[Dict[str, Any]]:
        payload: List[Dict[str, Any]] = []
        entries_by_id: Dict[int, Dict[str, Any]] = {}
        for spell_id in sorted(self.spells.keys()):
            spell = self.spells[spell_id]
            entry: Dict[str, Any] = {
                "ankama_id": spell.get("id"),
                "order": spell.get("order"),
                "admin_name": spell.get("adminName"),
                "icon_id": spell.get("iconId"),
                "script_id": spell.get("scriptId"),
                "script_id_critical": spell.get("scriptIdCritical"),
                "script_params": spell.get("scriptParams"),
                "script_params_critical": spell.get("scriptParamsCritical"),
                "flags": spell.get("m_flags"),
                "base_preview_zone": _convert_zone(spell.get("basePreviewZoneDescr")),
                "bound_scripts": _convert_script_usages(spell.get("boundScriptUsageData")),
                "critical_bound_scripts": _convert_script_usages(spell.get("criticalHitBoundScriptUsageData")),
            }

            self._assign_localized_fields(entry, "name", spell.get("nameId"))
            self._assign_localized_fields(entry, "description", spell.get("descriptionId"))

            type_id = spell.get("typeId")
            if type_id is not None:
                entry.update(self._type_names(int(type_id)))

            variant_block = self._variant_block(int(spell_id))
            if variant_block:
                entry["variant_group"] = variant_block

            levels = self._spell_levels(spell)
            entry["levels"] = levels
            entry["level_count"] = len(levels)
            entry["max_grade"] = max((lvl.get("grade") or 0 for lvl in levels), default=0)
            breed_ids = {lvl.get("spell_breed") for lvl in levels if lvl.get("spell_breed")}
            # Recent classes (Forgelance) carry the breed only in spell_variants
            variant_link = self.variant_lookup.get(int(spell_id))
            if variant_link and variant_link.breed_id:
                breed_ids.add(self._variant_owner(variant_link))
            breed_ids = sorted(breed_ids)
            if breed_ids:
                entry["breed_ids"] = breed_ids
            entry["level_requirements"] = [lvl.get("min_player_level") for lvl in levels]
            stack_cap_hint = self._infer_stack_cap(entry)
            damage_templates = self._build_damage_templates(
                levels, stack_cap_override=stack_cap_hint,
                placed=self._placed_blocks(levels))
            if damage_templates:
                entry["damage_templates"] = damage_templates

            payload.append(entry)
            entries_by_id[int(spell_id)] = entry

        self.spell_entries_by_id = entries_by_id
        self._attach_variant_links(entries_by_id)
        return payload

    def write(self, payload: List[Dict[str, Any]]) -> None:
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {len(payload)} spells -> {self.output_path}")
        if self.missing_levels:
            missing = len(self.missing_levels)
            print(f"Warning: {missing} spell level IDs were referenced but missing from spell_levels.json", file=sys.stderr)
        if self.missing_effects:
            missing = len(self.missing_effects)
            print(f"Warning: metadata missing for {missing} effect IDs", file=sys.stderr)

    def write_spell_names(self, payload: Sequence[Mapping[str, Any]], output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        names: Dict[str, Dict[str, str]] = {}
        for spell in payload:
            name_en = (spell.get("name_en") or "").strip()
            if not name_en:
                continue

            localized: Dict[str, str] = {}
            for lang in self.languages:
                value = spell.get(f"name_{lang}")
                if isinstance(value, str) and value.strip():
                    localized[lang] = value.strip()

            if localized:
                names.setdefault(name_en, localized)

        # Dofus 3 and the beta share this file with different spell lists.
        merged: Dict[str, Dict[str, str]] = {}
        if output_path.exists():
            try:
                existing = json.loads(output_path.read_text(encoding="utf-8"))
            except ValueError:
                existing = None
            if isinstance(existing, dict):
                merged.update(existing)
        merged.update(names)

        output_path.write_text(json.dumps(merged, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        print(f"Wrote {len(merged)} spell names -> {output_path}")

    def _ensure_breeds(self) -> None:
        if self._breeds is not None:
            return
        breed_path = self.dataset_dir / "breeds.json"
        if not breed_path.exists():
            raise FileNotFoundError(
                f"Class output requested but breeds.json is missing under {self.dataset_dir}"
            )
        self._breeds = _load_datacenter_table(breed_path)
        self._breed_names = {}
        self._breed_books = {}
        for breed_id, record in self._breeds.items():
            localized = self._localized_map(record.get("shortNameId")) or {}
            self._breed_names[breed_id] = localized
            book = {int(spell_id) for spell_id in _unwrap_array(record.get("breedSpellsId"))}
            for spell_id in list(book):
                link = self.variant_lookup.get(spell_id)
                if link:
                    book.update(link.spell_ids)
            self._breed_books[breed_id] = book
        self._variant_owners = self._adopted_variant_groups()
        for variant_id, breed_id in self._variant_owners.items():
            for link in self.variant_lookup.values():
                if link.variant_id == variant_id and self._breed_books.get(breed_id):
                    self._breed_books[breed_id].update(link.spell_ids)

    def _adopted_variant_groups(self) -> Dict[int, int]:
        """{variant id: breed id} for groups filed under no real breed whose spell type names one breed in every language."""
        assert self._breed_names is not None
        owners: Dict[int, int] = {}
        links = {link.variant_id: link for link in self.variant_lookup.values()}
        for variant_id, link in links.items():
            if link.breed_id in self._breed_names:
                continue
            type_ids = {(self.spells.get(spell_id) or {}).get("typeId") for spell_id in link.spell_ids}
            if len(type_ids) != 1 or None in type_ids:
                continue
            kind = self.spell_types.get(int(next(iter(type_ids)))) or {}
            kind_names = self._localized_map(kind.get("longNameId")) or {}
            matches = []
            for breed_id, breed_names in self._breed_names.items():
                pairs = [(breed_names.get(lang), kind_names.get(lang)) for lang in self.languages]
                pairs = [(breed, kind_name) for breed, kind_name in pairs if breed and kind_name]
                if pairs and all(re.search(r"\b%s\b" % re.escape(breed), kind_name)
                                 for breed, kind_name in pairs):
                    matches.append(breed_id)
            if len(matches) == 1:
                owners[variant_id] = matches[0]
        return owners

    def _variant_owner(self, link: "VariantLink") -> int:
        """The breed a variant group belongs to, reading the spell type when its own breed id is a placeholder."""
        if self._breeds is None and (self.dataset_dir / "breeds.json").exists():
            self._ensure_breeds()
        return self._variant_owners.get(link.variant_id, link.breed_id)

    def _in_breed_book(self, breed_id: int, spell_id: Any) -> bool:
        """Whether the breed's spell book holds the spell; a breed without a book takes every spell naming it."""
        book = self._breed_books.get(breed_id)
        return not book or int(spell_id or 0) in book

    def _class_key(self, breed_id: int) -> str:
        assert self._breed_names is not None
        name = self._breed_names.get(breed_id, {}).get("en")
        return name or f"breed_{breed_id}"

    def _spell_for_class(self, entry: Mapping[str, Any]) -> Dict[str, Any]:
        keep_keys = {
            "ankama_id",
            "order",
            "icon_id",
            "script_id",
            "script_id_critical",
            "script_params",
            "script_params_critical",
            "base_preview_zone",
            "bound_scripts",
            "critical_bound_scripts",
            "type_id",
            "level_count",
            "max_grade",
            "variant_group",
            "levels",
            "flags",
            "breed_ids",
            "level_requirements",
            "damage_templates",
            "variant_link",
        }
        spell: Dict[str, Any] = {}
        for key in keep_keys:
            if key in entry:
                spell[key] = copy.deepcopy(entry[key])

        for lang in self.languages:
            for prefix in ("name", "description", "type_name", "type_short_name"):
                key = f"{prefix}_{lang}"
                if key in entry:
                    spell[key] = entry[key]
        return spell

    def build_class_map(self, payload: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
        self._ensure_breeds()
        assert self._breed_names is not None
        grouped: Dict[str, Dict[str, Any]] = {}
        for entry in payload:
            breed_ids = [bid for bid in entry.get("breed_ids", [])
                         if bid in self._breed_names and self._in_breed_book(bid, entry.get("ankama_id"))]
            if not breed_ids:
                continue
            class_spell = self._spell_for_class(entry)
            for breed_id in breed_ids:
                key = self._class_key(breed_id)
                container = grouped.setdefault(
                    key,
                    {
                        "breed_id": breed_id,
                        "names": self._breed_names[breed_id],
                        "spells": [],
                    },
                )
                container["spells"].append(copy.deepcopy(class_spell))

        for class_data in grouped.values():
            class_data["spells"].sort(
                key=lambda spell: (spell.get("order") or 0, spell.get("ankama_id") or 0)
            )

        default_spells = self._build_default_spells(payload)
        if default_spells:
            grouped["default"] = {
                "breed_id": None,
                "names": {"en": "default"},
                "spells": default_spells,
            }
        return grouped

    def _build_default_spells(self, payload: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
        spells: List[Dict[str, Any]] = []
        missing: List[str] = []
        for spec, entry in select_default_spells(payload):
            if not entry:
                missing.append(spec.name)
                continue
            spells.append(self._spell_for_class(entry))

        if missing:
            print(
                "Warning: the following default spells were not found in the payload: "
                + ", ".join(missing),
                file=sys.stderr,
            )
        return spells

    def write_class_map(self, class_map: Mapping[str, Any], output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(class_map, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {sum(len(data['spells']) for data in class_map.values())} class spells -> {output_path}")


def select_default_spells(
    payload: Sequence[Mapping[str, Any]],
) -> List[Tuple[DefaultSpellSpec, Optional[Mapping[str, Any]]]]:
    """[(spec, the client's spell or None)], the id first, then the best named one."""
    lookup: Dict[str, List[Mapping[str, Any]]] = {}
    by_ankama_id: Dict[int, Mapping[str, Any]] = {}
    for spell in payload:
        try:
            ankama_id = int(spell.get("ankama_id"))
        except (TypeError, ValueError):
            ankama_id = 0
        if ankama_id:
            # Shared ids (25802 Friendship / Alchemical Word): keep the one with damage rows
            known = by_ankama_id.get(ankama_id)
            if known is None or (not known.get("damage_templates")
                                 and spell.get("damage_templates")):
                by_ankama_id[ankama_id] = spell
        name = (spell.get("name_en") or "").strip().lower()
        if name:
            lookup.setdefault(name, []).append(spell)

    chosen = []
    for spec in DEFAULT_DAMAGE_SPELL_SPECS:
        # Id first, Ankama renames spells (Ebony Dofus attack is "Ebony Black" now)
        spell = by_ankama_id.get(spec.ankama_id) if spec.ankama_id else None
        if spell is None:
            spell = _best_named_candidate(lookup.get(spec.name.lower(), []), spec)
        chosen.append((spec, spell))
    return chosen


def _best_named_candidate(
    candidates: Sequence[Mapping[str, Any]], spec: DefaultSpellSpec
) -> Optional[Mapping[str, Any]]:
    if not candidates:
        return None

    def score(spell: Mapping[str, Any]) -> tuple:
        variant_penalty = 1 if spec.prefer_variant and not spell.get("variant_group") else 0
        breed_ids = spell.get("breed_ids") or []
        breed_penalty = 1 if breed_ids and not all(
            _is_player_breed(bid) for bid in breed_ids) else 0
        damage_penalty = 0 if spell.get("damage_templates") else 1
        return (variant_penalty, breed_penalty, damage_penalty, spell.get("ankama_id") or 0)

    return min(candidates, key=score)


def _is_player_breed(breed_id: Any) -> bool:
    try:
        value = int(breed_id)
    except (TypeError, ValueError):
        return False
    return 1 <= value <= 19


def parse_args(argv: Optional[Iterable[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-root", type=Path, default=RAW_ROOT, help="Root folder that contains datacenter dumps")
    parser.add_argument("--tag", required=True, help="Datacenter tag (sub-folder inside --raw-root)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Destination JSON file")
    parser.add_argument("--names-output", type=Path, default=DEFAULT_NAMES_OUTPUT, help="Destination compact JSON file for localized spell names")
    parser.add_argument("--languages", nargs="+", default=list(LANGUAGES), help="Language files to merge (default: en fr es pt de)")
    parser.add_argument(
        "--class-output",
        type=Path,
        help="Optional path to write class-only spells grouped similarly to DAMAGE_SPELLS",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Iterable[str]] = None) -> int:
    args = parse_args(argv)
    dataset_dir = args.raw_root / args.tag
    try:
        transformer = SpellTransformer(dataset_dir=dataset_dir, output_path=args.output, languages=args.languages)
        payload = transformer.build()
        transformer.write(payload)
        transformer.write_spell_names(payload, args.names_output)
        if args.class_output:
            class_map = transformer.build_class_map(payload)
            transformer.write_class_map(class_map, args.class_output)
        return 0
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
