#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import itertools
import json
import pprint
import re
import sys
import textwrap
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Dict, FrozenSet, Iterable, List, Mapping, MutableMapping, Optional, Sequence, Set, Tuple

try:
    from .get_spells import (BEST_ELEMENT_DESCRIPTION_TOKENS, BOMB_EFFECT_ID,
                             ELEMENT_ID_TO_TOKEN, PLACED_BY_EFFECT, STATE_IN_TARGET_MASK,
                             SpellTransformer, _load_datacenter_table, _zone_signature,
                             hp_share_of, select_default_spells)
    from .store_monster_spells import render_effect
except ImportError:
    from get_spells import (BEST_ELEMENT_DESCRIPTION_TOKENS, BOMB_EFFECT_ID,
                            ELEMENT_ID_TO_TOKEN, PLACED_BY_EFFECT, STATE_IN_TARGET_MASK,
                            SpellTransformer, _load_datacenter_table, _zone_signature,
                            hp_share_of, select_default_spells)
    from store_monster_spells import render_effect

AUTO_START = "# AUTO-GENERATED DAMAGE_SPELLS START"
AUTO_END = "# AUTO-GENERATED DAMAGE_SPELLS END"
AUTO_COMMENT = (
    "# The block below is overwritten by itemscraper/generate_damage_spells.py.\n"
    "# Do not edit it manually."
)

ELEMENT_LITERAL = {
    "NEUTRAL": "NEUTRAL",
    "EARTH": "EARTH",
    "FIRE": "FIRE",
    "WATER": "WATER",
    "AIR": "AIR",
}
BEST_ELEMENT_LABEL = "Hit in best element"
WORST_ELEMENT_LABEL = "Hit in worst element"
WORST_ELEMENT_DESCRIPTION_TOKENS = ("worst-element", "worst element")
WORST_ELEMENT_FACES = ("EARTH", "FIRE", "WATER", "AIR")
RANDOM_ELEMENT_LABEL = "Hit in one random element"
# One group of the effects with a chance lands per cast; must match spell_combo.DRAWN_LABEL
DRAWN_LABEL = "Drawn at random"
# Each row lands at its own odds; must match spells_view._DRAWN_HAND
DRAWN_HAND_LABEL = "Each element hits if one of its cards is drawn"
# Ebony Dofus poison takes the element of the attack that applies it
ATTACK_ELEMENT_LABEL = "Poison in the element of the attack"
# Rows read from the thing a spell places, labelled by kind; the site knows these heads
PLACED_LABELS = {
    "trap": ("Trap damage", "Trap heals"),
    "glyph": ("Glyph damage", "Glyph heals"),
    "bomb": ("Bomb damage", "Bomb heals"),
}

STAT_BUFF_CHARACTERISTICS = {
    10: "buff_str",
    11: "buff_vit",
    13: "buff_cha",
    14: "buff_agi",
    15: "buff_int",
    25: "buff_pow",
    49: "buff_finalheals",
    # 84 is Pushback Damage (effect 414)
    84: "buff_pshdam",
    107: "buff_final",
}

# Read on a row that lands on the caster (C), or on any fighter targeted (a,A) by a spell cast on oneself;
# their other a rows go to the targeted ally
_CASTER_BUFFS = {
    16: "buff_dam",
    18: "buff_ch",
    86: "buff_cridam",
}
# 123, % spell damage: its one boost here, Berserk's, is read with the caster's life (caster_gauges)
_CASTER_BUFFS_BY_REACH = {**_CASTER_BUFFS, 120: "buff_perrandam", 125: "buff_permedam"}
CASTER_BUFF_CHARACTERISTICS_BY_VERSION = {
    "dofus3": _CASTER_BUFFS_BY_REACH,
    "beta": _CASTER_BUFFS_BY_REACH,
    "dofus2": {**_CASTER_BUFFS, 120: "buff_perrandam", 123: "buff_perspedam", 125: "buff_permedam"},
}
CASTER_BUFF_CHARACTERISTICS = CASTER_BUFF_CHARACTERISTICS_BY_VERSION["dofus3"]
WEAPON_POWER_CHARACTERISTIC = 103
WEAPON_SKILL_READ_BY_VERSION = {"dofus3": True, "beta": True, "dofus2": True}
WEAPON_SKILL_READ_FROM_THE_CLIENT = False
# The engine counts the mean of a rolled buff_cridam
CASTER_BUFF_TOKENS = frozenset(
    token for tokens in CASTER_BUFF_CHARACTERISTICS_BY_VERSION.values() for token in tokens.values()
) - {"buff_cridam"}

# P with these letters: the caster's own summons ("a,P", "i,P,F5789"). "h,P" is the summoner, the caster
OWN_SUMMONS_ONLY_MASK_LETTERS = frozenset("PagijU")

# Client leaves bonus_type at 0 for 107 and 49, the sign is in the label
ALWAYS_BUFF_TOKENS = {"buff_final", "buff_finalheals"}

# Buff rows where only one applies. Per version: an id can be another spell
NOT_A_SELF_BUFF_BY_VERSION = {
    "dofus3": {
        # Ecaflip, Roulette: one random effect
        12840: "effet al",
        # Huppermage, Elemental Drain: one state, so one characteristic
        13672: "mentaire sur l'ennemi cibl",
        # Eniripsa, Alchemical Word: one element in the flask. Id shared with Friendship Word
        25802: "selon le contenu",
        # Eniripsa, Commotion: the final damage of the Will-o'-the-Wisps
        25856: "tous les Feux Follets du lanceur",
        # Foggernaut, Evolution and Hypertension: the range starts at 1, so never the caster
        13832: "sur un allié : augmente sa puissance",
        13868: "sur un allié : augmente sa puissance",
    },
    "beta": {
        12840: "effet al",
        13672: "mentaire sur l'ennemi cibl",
        25802: "selon le contenu",
        25856: "tous les Feux Follets du lanceur",
        13832: "sur un allié : augmente sa puissance",
        13868: "sur un allié : augmente sa puissance",
    },
    "dofus2": {
        12840: "effet al",
        # Elemental Drain, worded differently in Dofus 2
        13672: "mentaire de l'ennemi cibl",
        # No 25802: in Dofus 2 that id is only Friendship Word
        25856: "tous les Feux Follets du lanceur",
        13832: "sur un allié : augmente la puissance",
        13868: "sur un allié : augmente la puissance",
    },
}

NOT_A_SELF_BUFF = NOT_A_SELF_BUFF_BY_VERSION["dofus3"]

# Not excluded: Sublimation (rows add up), Runification (unclear)

# Client trigger codes: I is on cast, TB/TE land late, PD/XPD need pushback, P|MA a push or pull
DELAYED_TRIGGERS = {
    'TB': 'turn_begin',
    'TE': 'turn_end',
}
CONDITIONAL_TRIGGERS = {
    frozenset(('PD',)): 'pushback',
    frozenset(('PD', 'XPD')): 'pushback',
    frozenset(('XPD',)): 'pushback',
    frozenset(('P', 'MA')): 'attracted_or_pushed',
}
BUFF_TRIGGERS = {
    **CONDITIONAL_TRIGGERS,
    frozenset(('DIS',)): 'dispelled',
    frozenset(('DIS', 'DM')): 'attacked_in_close_combat_or_dispelled',
    frozenset(('CCMPARR',)): 'target_uses_mp',
    frozenset(('DE',)): 'earth_attack_suffered',
    frozenset(('DF',)): 'fire_attack_suffered',
    frozenset(('DW',)): 'water_attack_suffered',
    frozenset(('DA',)): 'air_attack_suffered',
}

# Per version: a buff row whose every effect has a delay or a trigger other than the cast does not land on it
BUFFS_WAIT_FOR_THEIR_TRIGGER_BY_VERSION = {
    "dofus3": True,
    "beta": True,
    "dofus2": True,
}
BUFFS_WAIT_FOR_THEIR_TRIGGER = False

# Whether the value a stat gets on the cast stays when a later row of it waits for a trigger (Gnaw)
THE_CAST_VALUE_STAYS_BY_VERSION = {
    "dofus3": True,
    "beta": True,
    "dofus2": False,
}
THE_CAST_VALUE_STAYS = False


def _trigger_tokens(triggers):
    """(delayed token, conditional token) for one row's trigger string."""
    codes = {code for code in str(triggers or '').split('|') if code}
    if not codes or codes == {'I'}:
        return None, None
    if len(codes) == 1:
        delayed = DELAYED_TRIGGERS.get(next(iter(codes)))
        if delayed:
            return delayed, None
    return None, CONDITIONAL_TRIGGERS.get(frozenset(codes))


def _rows_that_wait(normal_rows):
    """({index: delayed token}, {index: conditional token})."""
    delayed, conditional = {}, {}
    for index, row in enumerate(normal_rows):
        late, gated = _trigger_tokens(row.get("triggers"))
        if late:
            delayed[index] = late
        elif gated:
            conditional[index] = gated
    return delayed, conditional


# An effect's delay is the number of turns before it lands
LATER_TURN = "later_turn"
# What a buff waits for when it needs a state only a later row of its own cast puts on the same allies
INITIAL_ALLY = "initial_ally"
# What a buff waits for when only whoever stands in the aura the cast places has it
IN_THE_AURA = "in_the_aura"
# What the poison of a cast through a portal waits for, by its trigger
PORTAL_POISONS = {"TB": "portal_turn_begin", "TE": "portal_turn_end"}
# Mask letters of the caster and of the enemies
CASTER_OR_ENEMY_MASK_LETTERS = frozenset("CA")

# Per version: what a spell's text says about the turn its delayed rows land
_MODERN_DELAYED_WHEN = {
    12936: "double_dies",   # Sram, Plotter
}

DELAYED_WHEN_BY_VERSION = {
    "dofus3": _MODERN_DELAYED_WHEN,
    "beta": _MODERN_DELAYED_WHEN,
    "dofus2": {
        12936: "double_dies",   # Sram, Plotter
    },
}

DELAYED_WHEN = DELAYED_WHEN_BY_VERSION["dofus3"]

# Per version: rows marked "I" that copy what a sub-spell cast with a delay deals
DELAYED_ROWS_BY_VERSION = {
    "dofus3": {},
    "beta": {},
    "dofus2": {
        # The burst of 25894, cast on the target with a one-turn delay or when dispelled
        25875: {1: LATER_TURN, 2: LATER_TURN},   # Eniripsa, Cryotherapy
        # The heal of 25897, cast at the target's turn end (TE)
        25880: {1: "turn_end"},   # Eniripsa, Flowery Word
    },
}

DELAYED_ROWS = DELAYED_ROWS_BY_VERSION["dofus3"]


def _stamp_delays(spell, rows, critical):
    """Copies the delay of each damage effect onto the rows it writes; why it could not, or None."""
    problem = None
    for level_idx, level in enumerate(spell.get("levels") or []):
        seen: Dict[Tuple[Any, ...], int] = {}
        for effect in level.get("critical_effects" if critical else "effects") or []:
            metadata = effect.get("effect_metadata") or {}
            if metadata.get("category") != 2 or hp_share_of(metadata):
                continue
            ranges = SpellTransformer._format_range(effect.get("dice"))
            text = ((metadata.get("description") or {}).get("en") or "").lower()
            token = ELEMENT_ID_TO_TOKEN.get(effect.get("effect_element"))
            best = not token and any(word in text for word in BEST_ELEMENT_DESCRIPTION_TOKENS)
            if not ranges or not (token or best):
                continue
            situation = "%s|%s" % (effect.get("target_mask") or "",
                                   _zone_signature(effect.get("zone")))
            # Rows follow the effect order: the nth effect of a shape wrote the nth row of it
            shape = (situation, token, best, "steal" in text, "heal" in text, ranges)
            rank = seen.get(shape, 0)
            seen[shape] = rank + 1
            delay = effect.get("delay") or 0
            if delay <= 0:
                continue

            def unit(idx):
                return rows[idx].get("best_element_group") if best else idx

            matches = [
                idx for idx, row in enumerate(rows)
                if row.get("situation") == situation
                and (bool(row.get("best_element_group")) if best
                     else row.get("element") == token)
                and bool(row.get("steals")) == ("steal" in text)
                and bool(row.get("heals")) == ("heal" in text)
                and level_idx < len(row.get("ranges") or ())
                and row["ranges"][level_idx] == ranges]
            units = list(dict.fromkeys(unit(idx) for idx in matches))
            if rank >= len(units):
                problem = problem or "an effect with a delay writes no row"
                continue
            for idx in matches:
                if unit(idx) == units[rank]:
                    rows[idx]["delay"] = delay
    return problem


def _lands_on_cast(triggers):
    return {code for code in str(triggers or '').split('|') if code} <= {'I'}


def _delayed_rows(ankama_id, rows, crit_rows=()):
    """{row index: when} for the rows DELAYED_ROWS lists for this spell, each marked on cast."""
    listed = DELAYED_ROWS.get(ankama_id) or {}
    for index in listed:
        for table in (rows, crit_rows) if crit_rows else (rows,):
            if index >= len(table):
                raise RuntimeError("spell %s has no row %d to delay" % (ankama_id, index))
            if not _lands_on_cast(table[index].get("triggers")):
                raise RuntimeError("row %d of spell %s waits on %s, not on the cast" % (
                    index, ankama_id, table[index].get("triggers")))
    return dict(listed)


def _unread_trigger(rows, conditional, delayed):
    """Why a row waiting on a trigger would count as landing on the cast, or None."""
    for idx, row in enumerate(rows or ()):
        if (not _lands_on_cast(row.get("triggers")) and idx not in conditional
                and idx not in delayed):
            return "row %d waits on trigger %s, which no token reads" % (
                idx, row.get("triggers"))
    return None


def _late_rows(rows, from_triggers, when, held):
    """{index: when} for the rows landing on a later turn, by trigger else by delay."""
    late = dict(from_triggers)
    for idx, row in enumerate(rows):
        if (row.get("delay") and idx not in late and idx not in held
                and _lands_on_cast(row.get("triggers"))):
            late[idx] = when
    return dict(sorted(late.items()))


# Per version: the same id can be another spell in 2.73 (12882 Cheek / Nerve)
_MODERN_CONDITIONAL_ROWS = {
    # Noa: row marked "I" but only lands on pushback
    23735: {1: "pushback"},   # Forgelance, Noa
    # Persecuting Arrow: row 1 lands next turn, only out of line of sight
    32433: {1: "out_of_sight"},   # Cra, Persecuting Arrow
    # Row 1 is what the state pays out later, the client marks it "I"
    12859: {1: "critical_hit"},   # Ecaflip, Fate of Ecaflip (row 0 steals HP)
    12880: {1: "no_critical_hit"},   # Ecaflip, Misfortune (row 0 steals HP)
    14311: {1: "healed"},   # Ecaflip, Peril (row 0 steals HP)
    12882: {1: "displaced"},   # Ecaflip, Cheek (row 0 steals HP)
    13353: {1: "ap_removal"},   # Enutrof, Hard Cash (row 0 has the cast's a,A mask)
    13363: {1: "mp_removal"},   # Enutrof, Placer Mining (row 0 has the cast's a,A mask)
    13352: {1: "range_removal"},   # Enutrof, Collapse (row 0 has the cast's a,A mask)
    # Row 1 is the damage of the sub-spell the H trigger casts
    13368: {1: "healed"},   # Enutrof, Firedamp Explosion
    14651: {1: "telefragged"},   # Xelor, Fob (row 1 has the area zone)
    13576: {1: "doll_dies"},   # Sadida, Voodoo Curse
    # Row 0 is the tooltip of the poison a sub-spell lays on each MP the target uses (CCMPARR)
    13517: {0: "target_uses_mp"},   # Sadida, Ardent Thistles
    # Row 1's zone spares the centre cell: it never hits the target itself
    13147: {1: "around_the_target_at_turn_end"},   # Iop, Sentence
    13568: {1: "around_the_target_at_turn_end"},   # Sadida, Bush Fire
    # Tooltip of 32434, run at the end of the caster's turn on a target in line with it
    32432: {1: "aligned_at_turn_end"},   # Cra, Boomerang Arrow
    # Row 2 is marked "I" but lands early, on pushback damage
    32448: {2: "pushback"},   # Cra, Tyrannical Arrow
    # Row 4 has the ring zone the spell only uses on a Will-o'-the-Wisp
    25856: {4: "around_a_wisp"},   # Eniripsa, Commotion
    # Rows 4 to 7 are the flask's, dealt when it is destroyed
    25802: {4: "flask_destroyed", 5: "flask_destroyed", 6: "flask_destroyed",
            7: "flask_destroyed"},   # Eniripsa, Alchemical Word
    # Row 1 has the ring zone of the cast on the caster
    23268: {1: "on_the_caster"},   # Forgelance, Jormun
    # Row 0 has the g mask, an ally only; rows 6, 8, 11 the ring zone that spares the new target
    32446: {0: "on_ally", 6: "initial_enemy", 8: "initial_enemy",
            11: "initial_enemy"},   # Cra, Devouring Arrow
    # Bellaphone, from 3.8
    33220: dict.fromkeys((4, 5, 6, 7), "target_uses_ap"),
    33227: dict.fromkeys((4, 5, 6, 7), "enemy_enters_the_bellaura"),
    33233: dict.fromkeys((4, 5, 6, 7), "enemy_leaves_the_bellaura"),
    # Tooltip of 24003, cast when the target suffers trap damage (DT)
    12903: dict.fromkeys(range(4), "trap_damage"),   # Sram, Chakra Concentration
    # Tooltip of the hit on whoever attacks the caster in melee after its turn (TE, then DM)
    23386: dict.fromkeys(range(4), "trigger"),   # Forgelance, Parry
    # Tooltip of 13507, run when a bomb or an activation spell sets the bomb off (EOFF641, EOFF665)
    13479: dict.fromkeys(range(4), "trigger"),   # Rogue, Sticky Bomb
    # Tooltip of 25508, run by the spells that throw while the Barrel is carried (E4030)
    12826: dict.fromkeys(range(4), "state"),   # Pandawa, Inebriation
}

CONDITIONAL_ROWS_BY_VERSION = {
    "dofus3": _MODERN_CONDITIONAL_ROWS,
    # beta: same client, one patch ahead
    "beta": _MODERN_CONDITIONAL_ROWS,
    # 2.73 marks all these rows "I"
    "dofus2": {
        23735: {1: "pushback"},   # Forgelance, Noa
        13823: {1: "pushback"},   # Foggernaut, Pilfer
        12859: {1: "critical_hit"},   # Ecaflip, Fate of Ecaflip (row 0 steals HP)
        # Row 1 copies the hit of 29939, cast at the target's turn end (TE) unless a critical hit took it off (CC)
        12880: {1: "no_critical_hit"},   # Ecaflip, Misfortune (row 0 steals HP)
        # Row 1 copies the hit of 30134, cast when the target is healed (H)
        14311: {1: "healed"},   # Ecaflip, Peril (row 0 steals HP)
        # Rows 3 and 4 are those of RUN_ON_A_SUMMON
        25856: {3: "allies_around_a_wisp", 4: "around_a_wisp"},   # Eniripsa, Commotion
        13353: {1: "ap_removal"},   # Enutrof, Hard Cash
        13363: {1: "mp_removal"},   # Enutrof, Placer Mining
        13352: {1: "range_removal"},   # Enutrof, Collapse
        13368: {1: "healed"},   # Enutrof, Firedamp Explosion
        13576: {1: "doll_dies"},   # Sadida, Voodoo Curse
        13147: {1: "around_the_target_at_turn_end"},   # Iop, Sentence
        # Row 1 shows the damage a sub-spell deals at turn end in a C2,1 ring
        13568: {1: "around_the_target_at_turn_end"},   # Sadida, Bush Fire
        # Row 1 is the weaker damage of the cast on the caster
        23268: {1: "on_the_caster"},   # Forgelance, Jormun
        # Row 1 copies the hit of 19766, cast when the target leaves Telefrag (EOFF251)
        13244: {1: "telefrag_ends"},   # Xelor, Hand
        # Row 1 copies the hit of a sub-spell cast on an MP removal attempt (MPA)
        13517: {1: "mp_removal"},   # Sadida, Ardent Thistles
        # Row 2 copies what 13089 deals at the target's turn end in a C2,1 ring
        13085: {2: "around_the_target_at_turn_end"},   # Cra, Exploding Arrow
        # Rows 1, 3 and 5 are each Stack's twin on allies, masked a,f5908,f5907
        13074: {1: "on_ally", 3: "on_ally", 5: "on_ally"},   # Cra, Redemption Arrow
        # The same C63,1 ring as 32446: the steal goes to the enemy the spell left
        13084: {4: "initial_enemy", 5: "initial_enemy", 6: "initial_enemy"},   # Cra, Devouring Arrow
        # Tooltip of 24003, cast when the target suffers trap damage (DT)
        12903: dict.fromkeys(range(4), "trap_damage"),   # Sram, Chakra Concentration
        # Tooltip of the hit on the enemy that destroys the shovel
        29755: dict.fromkeys(range(4), "trigger"),   # Enutrof, Lucky Shovel
        # Tooltip of the hit on whoever attacks the caster in melee after its turn (TE, then DM)
        23386: dict.fromkeys(range(4), "trigger"),   # Forgelance, Parry
        # Row 1 needs the target in the area of the caster and of one of its Toads
        14016: {1: "trigger"},   # Osamodas, Batra
        # 25908 and 25924 hit an enemy already painted (E4244); on any other the cast only paints
        25866: dict.fromkeys(range(12), "state"),   # Eniripsa, Tribal Paintbrush
        # Tooltip of 13507, run when a bomb or an activation spell sets the bomb off (EOFF641, EOFF665)
        13479: dict.fromkeys(range(4), "trigger"),   # Rogue, Sticky Bomb
        # Tooltip of 25508, run by the spells that throw while the Barrel is carried (E4030)
        12826: dict.fromkeys(range(4), "state"),   # Pandawa, Inebriation
        # Row 2 is the poison's second tick, a turn after the first
        12815: {2: LATER_TURN},   # Pandawa, Distillation
    },
}

CONDITIONAL_ROWS = CONDITIONAL_ROWS_BY_VERSION["dofus3"]

# Mask of a row only the tooltip has: no monster has this id
NO_SUCH_MONSTER_MASK = re.compile(r"(?:^|,)F50000(?:,|$)")

# Sram, Misconstrual and Mortuary Mark: one point of Neutral damage
_MODERN_NO_HIT_PREVIEWS = frozenset((12945, 14313))

NO_HIT_PREVIEWS_BY_VERSION = {
    "dofus3": _MODERN_NO_HIT_PREVIEWS,
    "beta": _MODERN_NO_HIT_PREVIEWS,
    # And Chakra Concentration
    "dofus2": _MODERN_NO_HIT_PREVIEWS | {12903},
}

NO_HIT_PREVIEWS = NO_HIT_PREVIEWS_BY_VERSION["dofus3"]

# Rows alike but for their zone, one fighter never standing in two, with the French words of the area
ONE_HIT_IN_TWO_ZONES_BY_VERSION = {
    "dofus3": {},
    "beta": {},
    "dofus2": {
        # Forgelance, Maelstrom: the one cell both zones share has to be free
        23747: "en ligne jusqu'à la case ciblée et dans un demi-cercle de 2 cases",
        # Forgelance, Hot Iron: the square leaves out its centre
        23756: "dans un carré sans diagonale de 2 cases",
    },
}

ONE_HIT_IN_TWO_ZONES = ONE_HIT_IN_TWO_ZONES_BY_VERSION["dofus3"]

# A cast that needs the state giving its first boost never lands Stack 0, with the French words saying so
_MODERN_CAST_FROM_ITS_FIRST_STACK = {
    13300: "nécessite de consommer au moins un",   # Xelor, Knell
}

CAST_FROM_ITS_FIRST_STACK_BY_VERSION = {
    "dofus3": _MODERN_CAST_FROM_ITS_FIRST_STACK,
    "beta": _MODERN_CAST_FROM_ITS_FIRST_STACK,
    "dofus2": {
        **_MODERN_CAST_FROM_ITS_FIRST_STACK,
        14342: "nécessite de générer au moins une",   # Huppermage, Arcane Torrent
    },
}

CAST_FROM_ITS_FIRST_STACK = CAST_FROM_ITS_FIRST_STACK_BY_VERSION["dofus3"]

# The cast hits, then poisons whoever it has not poisoned yet, with the French words saying so
HIT_AND_POISON_OF_ONE_CAST_BY_VERSION = {
    "dofus3": {},
    "beta": {},
    "dofus2": {
        12815: "ne sont pas réappliqués sur les cibles déjà dans l'état",   # Pandawa, Distillation
    },
}

HIT_AND_POISON_OF_ONE_CAST = HIT_AND_POISON_OF_ONE_CAST_BY_VERSION["dofus3"]

# Buffs a spell's summon gives the caster as it appears: (the spell it runs, the French words saying so)
BUFFS_FROM_THE_SUMMON_BY_VERSION = {
    "dofus3": {},
    "beta": {},
    "dofus2": {
        29755: (28584, "lorsqu'elle est invoquée, puis à chaque début de tour"),   # Enutrof, Lucky Shovel
    },
}

BUFFS_FROM_THE_SUMMON = BUFFS_FROM_THE_SUMMON_BY_VERSION["dofus3"]

# Buff rows the cast alone does not give, with the French words saying so
# Eniripsa, Tribal Paintbrush: cast on the caster, once per painted ally
_MODERN_HELD_BUFFS = {
    25866: ("state", "augmente les dommages poussée du lanceur pour chaque allié touché"),
    # Pandawa, Inebriation
    12826: ("state", "augmente la puissance de son invocateur lorsqu'il est porté"),
    # Feca, Reinforced Protection: each armour is worn in the glyph of its element, and a turn places one
    12997: ("state", "selon ses armures élémentaires actives"),
}

HELD_BUFFS_BY_VERSION = {
    "dofus3": _MODERN_HELD_BUFFS,
    "beta": _MODERN_HELD_BUFFS,
    "dofus2": {
        25866: ("state", "augmente les dommages poussée du lanceur par allié touché"),
        # Pandawa, Inebriation
        12826: ("state", "augmente la puissance de son invocateur lorsqu'il est porté"),
    },
}

HELD_BUFFS = HELD_BUFFS_BY_VERSION["dofus3"]

# Whether the buffs of the spells a cast runs on its caster, or places in an aura, are read
BUFFS_OF_THE_SPELLS_RUN_BY_VERSION = {
    "dofus3": True,
    "beta": True,
    "dofus2": False,
}
BUFFS_OF_THE_SPELLS_RUN = False

# Whether a poison only a cast through a portal lays is held back
PORTAL_POISONS_WAIT_BY_VERSION = {
    "dofus3": True,
    "beta": True,
    "dofus2": False,
}
PORTAL_POISONS_WAIT = False

# Whether a heal or a steal with the numbers of a hit on the same card has a line of its own
TWINS_OF_ANOTHER_KIND_DRAWN_BY_VERSION = {
    "dofus3": False,
    "beta": False,
    "dofus2": True,
}
TWINS_OF_ANOTHER_KIND_DRAWN = False

# {spell run on the target: the state it plants there}; run again, it leaves the target with its own hit
PLANTED_ON_THE_TARGET_BY_VERSION = {
    "dofus3": {},
    "beta": {},
    "dofus2": {29800: 3932},   # Forgelance, Incendiary Lance
}

PLANTED_ON_THE_TARGET = PLANTED_ON_THE_TARGET_BY_VERSION["dofus3"]

BARRED_BY_A_STATE = re.compile(r"^HS!(\d+)$")

# Devouring Arrow holds its ally row by hand: no enemy row repeats its hit
ALLY_ROWS_WITHOUT_AN_ENEMY_TWIN = frozenset((32446,))

# (mask token, label when the target meets it, label when not); the lowercase token is the negation
_MODERN_TARGET_CONDITIONS = (
    # Piercing Arrow: "greater on targets with shield points"
    (r"PB", "Target with shield points", "Target without shield points"),
    # Lethal Attack: "greater on targets with less than 50% of their HP"
    (r"V(\d+)", "Target with less than {}% of its HP",
     "Target with {}% of its HP or more"),
)

TARGET_CONDITIONS_BY_VERSION = {
    "dofus3": _MODERN_TARGET_CONDITIONS,
    # beta: same spell texts in spell_reference/beta.json
    "beta": _MODERN_TARGET_CONDITIONS,
    "dofus2": (
        # Lethal Attack: "greater on targets with less than 25% of their health points"
        (r"V(\d+)", "Target with less than {}% of its HP",
         "Target with {}% of its HP or more"),
    ),
}

TARGET_CONDITIONS = TARGET_CONDITIONS_BY_VERSION["dofus3"]

# Mask letters naming only summons, allied and enemy
SUMMON_MASK_LETTERS_BY_VERSION = {
    "dofus3": frozenset("jJ"),
    "beta": frozenset("jJ"),
    "dofus2": frozenset("jJ"),
}

SUMMON_MASK_LETTERS = SUMMON_MASK_LETTERS_BY_VERSION["dofus3"]

# a and A are every ally and every enemy, summons included
EVERY_FIGHTER_MASK_LETTERS = frozenset("aA")

SUMMON_FACE_LABELS = ("Target that is not a summon", "Target that is a summon")

ENEMY_ONLY_MASK = frozenset("A")

# Masks of a row that lands on allies only; g spares the caster
ALLY_ONLY_MASKS_BY_VERSION = {
    "dofus3": (frozenset("a"), frozenset("g")),
    "beta": (frozenset("a"), frozenset("g")),
    "dofus2": (frozenset("a"), frozenset("g")),
}

ALLY_ONLY_MASKS = ALLY_ONLY_MASKS_BY_VERSION["dofus3"]

# The fighter the caster carries; the area rows of a throw leave it out
CARRIED_MASK_LETTER_BY_VERSION = {
    "dofus3": "K",
    "beta": "K",
    "dofus2": "K",
}

CARRIED_MASK_LETTER = CARRIED_MASK_LETTER_BY_VERSION["dofus3"]

# Element rows that are the faces of one hit, with the French words saying so
_MODERN_ONE_ELEMENT_FACES = {
    # Eniripsa, Alchemical Word: the flask holds one element
    25802: "des dommages selon son contenu",
    # Huppermage, Runification and Manifestation: one rune, so one element
    13670: "une rune du lanceur pour voler de la vie",
    13710: "une rune du lanceur pour voler de la vie",
}

ONE_ELEMENT_FACES_BY_VERSION = {
    "dofus3": _MODERN_ONE_ELEMENT_FACES,
    "beta": _MODERN_ONE_ELEMENT_FACES,
    "dofus2": {
        # Huppermage, Runification and Manifestation: the one rune under an enemy
        13670: "dans l'élément de la rune",
        13710: "dans l'élément de la rune",
    },
}

ONE_ELEMENT_FACES = ONE_ELEMENT_FACES_BY_VERSION["dofus3"]

# The element whose damage each characteristic raises
ELEMENT_OF_A_BUFF = {
    "buff_str": "EARTH",
    "buff_int": "FIRE",
    "buff_cha": "WATER",
    "buff_agi": "AIR",
}

# Spells whose damage is cast by another spell, their own rows being the card's
HIT_BY_ANOTHER_SPELL_BY_VERSION = {
    "dofus3": {23735: 24959},   # Forgelance, Noa
    "beta": {23735: 24959},
    "dofus2": {},
}

HIT_BY_ANOTHER_SPELL = HIT_BY_ANOTHER_SPELL_BY_VERSION["dofus3"]

# Spells whose card leaves out what they run on a summon of the caster: (the spell run, the summons its mask names)
RUN_ON_A_SUMMON_BY_VERSION = {
    "dofus3": {},
    "beta": {},
    "dofus2": {25856: (28924, "a,P,F7376,F7377,F7378,F7379")},   # Eniripsa, Commotion
}

RUN_ON_A_SUMMON = RUN_ON_A_SUMMON_BY_VERSION["dofus3"]

# Spells listing the steal of a summon beside the caster's own, under a mask that names the summon alone
STEALS_OF_A_SUMMON_BY_VERSION = {
    "dofus3": frozenset(),
    "beta": frozenset(),
    "dofus2": frozenset((12740,)),   # Sacrier, Bloodthirsty Madness
}

STEALS_OF_A_SUMMON = STEALS_OF_A_SUMMON_BY_VERSION["dofus3"]
SUMMON_ALONE_MASK = re.compile(r"^g(?:,F\d+)+$")

# Spells whose rows are those of the runes they trigger, with the French words saying so
RUNES_TRIGGERED_BY_VERSION = {
    "dofus3": {},
    "beta": {},
    "dofus2": {
        13670: "déclenche toutes les runes du lanceur occupées par un ennemi",   # Runification
        13710: "déclenche la rune ciblée",   # Manifestation
    },
}

RUNES_TRIGGERED = RUNES_TRIGGERED_BY_VERSION["dofus3"]

# Spells landing the hits of the hand their caster holds, no file giving the odds of a hand
HELD_HANDS = {
    12853: "utilise la main gagnante",   # Ecaflip, Rekop
}

# Spells that draw cards, each raising the hit of its suit, with the French words saying so
DRAWN_HANDS = {
    29785: "pioche 4 cartes aléatoires",   # Ecaflip, Bluff
}

# Ecaflip, Jass, Luck, Blakjak, Belote: the first cast draws the Queen that raises the later ones
_MODERN_CARD_RECASTS = {
    12864: "les dommages du sort sont augmentés selon les cartes de pique dans la main",
    12848: "les dommages du sort sont augmentés selon les cartes de trèfle dans la main",
    12870: "les dommages du sort sont augmentés selon les cartes de cœur dans la main",
    12866: "les dommages du sort sont augmentés selon les cartes de carreau dans la main",
}

_MODERN_RECAST_STACKS = {
    **_MODERN_CARD_RECASTS,
    32435: "les dommages du sort sont augmentés après chaque lancer",
    32436: "les dommages du sort sont augmentés après chaque lancer",
    23263: "les dommages du sort sont augmentés après chaque lancer",
    32446: "le vol de vie est plus important après chaque lancer sur un même ennemi",
    13138: "sur le lanceur : augmente les dommages du sort",
    13146: "les dommages du sort sont augmentés après chaque lancer pour le tour en cours",
    13762: "les dommages du sort sont augmentés après chaque lancer si la cible est la proie",
    13768: "les dommages du sort sont augmentés après chaque lancer si la cible est la proie",
}

RECAST_STACKS_BY_VERSION = {
    "dofus3": _MODERN_RECAST_STACKS,
    "beta": _MODERN_RECAST_STACKS,
    "dofus2": {
        13138: "sur le lanceur : augmente les dommages du sort",
        13074: "les dommages du sort sont augmentés après chaque lancer",   # Cra, Redemption Arrow
        13084: "les dommages sont plus importants après chaque lancer sur une même cible",   # Cra, Devouring Arrow
        13146: "les dommages du sort sont augmentés après chaque lancer pour le tour en cours",   # Iop, Pygmachia
        13762: "les dommages du sort sont augmentés après chaque lancer si la cible est la proie",   # Ouginak, Marrow Bone
        13768: "les dommages du sort sont augmentés après chaque lancer si la cible est la proie",   # Ouginak, Carcass
    },
}

RECAST_STACKS = RECAST_STACKS_BY_VERSION["dofus3"]

PREY_ONLY_GROWTH = "si la cible est la proie"

STATE_GATED_RECASTS = frozenset({13084, 32446})

# A recast refreshes their one boost, which never stacks
ONE_BOOST_RECASTS = frozenset({13138})

# Each cast boosts their later casts with no stack cap, until their turn end removal
TURN_LONG_RECASTS = frozenset({13146})

# Each cast raises the AP cost of the later casts this turn, at most max_stack times
_AP_COST_GROWS = {
    12781: "le coût en PA du sort est augmenté après le premier lancer",   # Pandawa, Explosive Palm
}

AP_COST_GROWS_BY_VERSION = {
    "dofus3": _AP_COST_GROWS,
    "beta": _AP_COST_GROWS,
    "dofus2": _AP_COST_GROWS,
}

AP_COST_GROWS = AP_COST_GROWS_BY_VERSION["dofus3"]

# The cast gives its caster AP at once, the turn's one target standing in the Bellaura
_MODERN_AP_GAIN_FROM_THE_CARD = {
    33203: "augmente également les pa du lanceur si la cible est dans la bellaura",   # Bellaphone, Reminiscence
}

AP_GAIN_FROM_THE_CARD_BY_VERSION = {
    "dofus3": _MODERN_AP_GAIN_FROM_THE_CARD,
    "beta": _MODERN_AP_GAIN_FROM_THE_CARD,
    "dofus2": {},
}

AP_GAIN_FROM_THE_CARD = AP_GAIN_FROM_THE_CARD_BY_VERSION["dofus3"]

# The spell lists the buff of a cast through a portal and the lower one beside it; the count keeps the higher
PORTAL_BUFF_LABEL = "Through a portal"
# Target mask letters of a row cast through a portal, and of its twin cast directly
THROUGH_A_PORTAL_MASK_LETTER = "R"
NOT_THROUGH_A_PORTAL_MASK_LETTER = "r"
PORTAL_CARD_WORDS = "si le sort est projeté dans un portail"

# The boost gives the caster a state its own row forbids, so it lands once
_MODERN_ONE_STACK_FROM_ITS_OWN_STATE = {
    12781: "chaque effet est cumulable une fois",   # Pandawa, Explosive Palm
}

ONE_STACK_FROM_ITS_OWN_STATE_BY_VERSION = {
    "dofus3": _MODERN_ONE_STACK_FROM_ITS_OWN_STATE,
    "beta": _MODERN_ONE_STACK_FROM_ITS_OWN_STATE,
    "dofus2": {},
}

ONE_STACK_FROM_ITS_OWN_STATE = ONE_STACK_FROM_ITS_OWN_STATE_BY_VERSION["dofus3"]

# The card counts the MP used this turn; the tooltip row's trigger is I or an MP one
_MODERN_MP_STACKS_FROM_THE_CARD = {
    13358: "les dommages du sort sont augmentés pour chaque PM utilisé pour le tour en cours",   # Enutrof, Peat Bog
}

# The card names the value of a counter the turn's one target, standing in the Bellaura, lands on
_MODERN_COUNTER_FROM_THE_CARD = {
    33231: ("33278", 1, "si la cible est le seul ennemi dans la bellaura"),   # Bellaphone, Funeral
}

COUNTER_FROM_THE_CARD_BY_VERSION = {
    "dofus3": _MODERN_COUNTER_FROM_THE_CARD,
    "beta": _MODERN_COUNTER_FROM_THE_CARD,
    "dofus2": {},
}

COUNTER_FROM_THE_CARD = COUNTER_FROM_THE_CARD_BY_VERSION["dofus3"]

MP_STACKS_FROM_THE_CARD_BY_VERSION = {
    "dofus3": _MODERN_MP_STACKS_FROM_THE_CARD,
    "beta": _MODERN_MP_STACKS_FROM_THE_CARD,
    "dofus2": {},
}

MP_STACKS_FROM_THE_CARD = MP_STACKS_FROM_THE_CARD_BY_VERSION["dofus3"]

_MODERN_BOOSTS_AFTER_A_SKIPPED_TURN = {
    25882: "dans 2 tours si le sort n'est pas relancé au tour suivant",   # Eniripsa, Secret Word
}

BOOSTS_AFTER_A_SKIPPED_TURN_BY_VERSION = {
    "dofus3": _MODERN_BOOSTS_AFTER_A_SKIPPED_TURN,
    "beta": _MODERN_BOOSTS_AFTER_A_SKIPPED_TURN,
    "dofus2": {},
}

BOOSTS_AFTER_A_SKIPPED_TURN = BOOSTS_AFTER_A_SKIPPED_TURN_BY_VERSION["dofus3"]

# What the boosted copy of such a spell's rows waits for
CAST_TWO_TURNS_LATER = "cast_two_turns_later"
# Turns the boost of such a spell waits, and the turns it lasts
BOOST_DELAY = 2
BOOST_DURATION = 1

# Every card of a spell whose delayed boost of itself lands on its later casts says so
LATER_CAST_CARD_WORDS = "les dommages du sort sont augmentés"

# What the boosted copy of such a spell's rows waits for, by the turns its boost waits
CAST_TURNS_LATER = {
    1: "later_cast_1_turn",
    2: "later_cast_2_turns",
    3: "later_cast_3_turns",
    4: "later_cast_4_turns",
    6: "later_cast_6_turns",
}

_MODERN_BOOSTS_FROM_A_TARGET_STATE = {
    13256: "les dommages du sort sont augmentés avant d'appliquer les effets si la cible est téléfrag",   # Xelor, Clock
}

BOOSTS_FROM_A_TARGET_STATE_BY_VERSION = {
    "dofus3": _MODERN_BOOSTS_FROM_A_TARGET_STATE,
    "beta": _MODERN_BOOSTS_FROM_A_TARGET_STATE,
    "dofus2": {},
}

BOOSTS_FROM_A_TARGET_STATE = BOOSTS_FROM_A_TARGET_STATE_BY_VERSION["dofus3"]

# What the boosted copy of such a spell's rows waits for
ON_A_TELEFRAG_TARGET = "on_a_telefrag_target"
# Turns the boost such a cast leaves on the caster lasts
STATE_BOOST_DURATION = 3

# "x#1% damage sustained" on the fighters the row targets
DAMAGE_TAKEN_EFFECT_ID = 1163
# "Removes the effects of the #2 spell", the spell id in value
REMOVES_SPELL_EFFECTS_EFFECT_ID = 406
# "#3 state", the state in value
APPLIES_STATE_EFFECT_ID = 950
RUNS_A_SPELL_EFFECT_ID = 792
RUNS_A_SPELL_ON_THE_CASTER_EFFECT_ID = 2794
SPELL_COOLDOWN_EFFECT_ID = 1045
CASTER_IN_A_STATE = re.compile(r"^C,E(\d+)$")
MASK_STATES_READ_BY_VERSION = {"dofus3": True, "beta": True, "dofus2": True}
# The caster states the masks swap, of which one is always on
MASK_STATES: FrozenSet[int] = frozenset()
# A mask cast over another locks both masks of the state it takes off (effect 1045): a turn casts one
MASK_CAST_THIS_TURN = 0
# A Pandawa throws the fighter carried, and picks one up while sober only
CARRY_READ_BY_VERSION = {"dofus3": False, "beta": False, "dofus2": True}
CARRY_READ = False
CARRIES_EFFECT_ID, THROWS_EFFECT_ID = 50, 51
CARRIER, DRUNK, SOBER = 3, 498, 3531
PLACES_A_RUNE_EFFECT_ID = 2022
# "AP cost of the #1 spell +#3", the spell id in dice min
RAISES_ITS_AP_COST_EFFECT_ID = 296
# "+#1 AP"
GIVES_AP_EFFECT_ID = 111
# m_flags bit of a row only the tooltip shows; Dofus 2 has forClientOnly instead
CLIENT_ONLY_FLAG = 16
# Direct damage, and damage from an enemy of the bearer
DIRECT_DAMAGE_TRIGGERS = frozenset(("D", "DBE"))
# Rows casting the spell in dice min at the grade in dice max
CASTS_A_SPELL_EFFECT_IDS = frozenset((792, 1160, 2960))
# Places the spell in dice min as a glyph-aura, at the grade in dice max
PLACES_AN_AURA_EFFECT_ID = 1091
POINT_ZONE_SHAPE = ord("P")
RING_ZONE_SHAPE = ord("O")

# Effect uids the Dofus 2 client marks forClientOnly, read in main
CLIENT_ONLY_EFFECTS: frozenset = frozenset()
# {effect uid: rawZone} of the Dofus 2 rows, read in main
RAW_ZONES: Dict[Any, str] = {}
# {bomb monster id: its explosion spell}, read in main
BOMB_SPELLS: Dict[int, int] = {}

BUFF_SORT_ORDER = {
    "buff_str": 0,
    "buff_int": 1,
    "buff_cha": 2,
    "buff_agi": 3,
    "buff_vit": 4,
    "buff_pow": 5,
    "buff_pshdam": 6,
    "buff_final": 7,
    "buff_finalheals": 8,
    "buff_dam": 9,
    "buff_ch": 10,
    "buff_cridam": 11,
    "buff_perspedam": 12,
    "buff_permedam": 13,
    "buff_perrandam": 14,
}

BASE_CLASSES = [
    "Eniripsa",
    "Iop",
    "Xelor",
    "Osamodas",
    "Feca",
    "Sacrier",
    "Ecaflip",
    "Enutrof",
    "Sram",
    "Sadida",
    "Cra",
    "Pandawa",
    "Rogue",
    "Masqueraider",
    "Foggernaut",
    "Eliotrope",
    "Huppermage",
    "Ouginak",
    "Forgelance",
    "Bellaphone",
]
CHARACTER_CLASSES = sorted(BASE_CLASSES)
FINAL_BUFF_TOKENS = ("buff_final", "buff_finalheals")
# With these the "C" of the child stays the first caster
KEEPS_THE_CASTER_EFFECT_IDS = frozenset((1160, 2960))
MOST_SUMMON_POINTS = 10
MP_DAMAGE_EFFECT_ID = 293
HEAL_BOOST_EFFECT_ID = 2935
MP_DAMAGE_TRIGGER_TOKEN = "MP"
DEFAULT_MP_DAMAGE_STACK_CAP = 10
MP_TRIGGER_EFFECT_ID = 1160


@dataclass
class SpellEntry:
    name: str
    level_requirements: List[int]
    non_crit_ranges: List[List[str]]
    crit_ranges: Optional[List[List[str]]]
    elements: List[str]
    steals: Optional[List[bool]]
    is_linked: Optional[Sequence[Any]]
    order: int
    ankama_id: int
    stacks: Optional[int] = None
    heals: Optional[List[bool]] = None
    aggregates: Optional[List[Tuple[str, List[int]]]] = None
    buff_scaling: Optional[Dict[str, Any]] = None
    casting: Optional[Dict[str, List[int]]] = None
    conditional: Optional[Dict[int, str]] = None
    delayed: Optional[Dict[int, str]] = None
    delayed_crit: Optional[Dict[int, str]] = None
    # Buff rows that do not land on the cast, with what each waits for
    waiting_buffs: Optional[Dict[int, str]] = None
    # Why a chance on the damage rows could not be read as one draw; never rendered
    draw_problem: Optional[str] = None
    # Why a delay could not be put on its row; never rendered
    delay_problem: Optional[str] = None
    # A row waiting on a trigger no token reads; never rendered
    trigger_problem: Optional[str] = None
    # A boost of its own damage that no row lands as the game does; never rendered
    boost_problem: Optional[str] = None
    stacks_on_recast: bool = False
    recast_needs_prey: bool = False
    # {id, start, faces, buffs, ap, moves} of the caster counter the turn carries
    counter: Optional[Dict[str, Any]] = None
    # Why the counter could not be read; never rendered
    counter_problem: Optional[str] = None
    # {forbids, gives}: the caster states barring the cast and the ones it puts on, per level
    caster_states: Optional[Dict[str, List[List[int]]]] = None
    # {draws, normal, critical}: per row, the base damage it lands and how many of the equally likely draws give it
    drawn_hits: Optional[Dict[str, Any]] = None
    # Its groups are the hands the caster may hold, so no turn counts it
    held_hand: bool = False


def _parse_damage_literal(literal: str) -> tuple[int, int]:
    parts = literal.split("-", 1)
    try:
        if len(parts) == 1:
            value = int(parts[0])
            return value, value
        return int(parts[0]), int(parts[1])
    except ValueError:
        return 0, 0


def _format_damage_literal(min_val: int, max_val: int) -> str:
    if min_val == max_val:
        return str(min_val)
    return f"{min_val}-{max_val}"


LEGACY_DEFAULT_SPELLS: Dict[str, SpellEntry] = {
    "Ebony Dofus": SpellEntry(
        name="Ebony Dofus",
        level_requirements=[180],
        non_crit_ranges=[["14-16"], ["14-16"], ["14-16"], ["14-16"]],
        crit_ranges=None,
        elements=["EARTH", "FIRE", "WATER", "AIR"],
        steals=None,
        is_linked=None,
        order=0,
        ankama_id=0,
    ),
    "Leek Pie": SpellEntry(
        name="Leek Pie",
        level_requirements=[97, 164],
        non_crit_ranges=[["6-8", "8-10"] for _ in range(4)],
        crit_ranges=[["8-10", "10-12"] for _ in range(4)],
        elements=["EARTH", "FIRE", "WATER", "AIR"],
        steals=None,
        is_linked=(2, "Burnt Pie"),
        order=0,
        ankama_id=0,
    ),
    "Weapon Skill": SpellEntry(
        name="Weapon Skill",
        level_requirements=[1],
        non_crit_ranges=[["300"]],
        crit_ranges=[["350"]],
    elements=["'buff_pow_weapon'"],
        steals=None,
        is_linked=None,
        order=0,
        ankama_id=0,
    ),
    "Pestilential Fog": SpellEntry(
        name="Pestilential Fog",
        level_requirements=[200],
        non_crit_ranges=[["16-18"], ["16-18"], ["16-18"], ["16-18"], ["16-18"]],
        crit_ranges=None,
        elements=["NEUTRAL", "EARTH", "FIRE", "WATER", "AIR"],
        steals=None,
        is_linked=None,
        order=0,
        ankama_id=0,
    ),
    "Scurvion Toxicity": SpellEntry(
        name="Scurvion Toxicity",
        level_requirements=[200],
        non_crit_ranges=[["6-8"], ["6-8"], ["6-8"], ["6-8"], ["6-8"]],
        crit_ranges=None,
        elements=["NEUTRAL", "EARTH", "FIRE", "WATER", "AIR"],
        steals=None,
        is_linked=None,
        order=0,
        ankama_id=0,
    ),
}


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--class-json",
        type=Path,
        default=Path("itemscraper/transformed_class_spells.json"),
        help="Path to transformed_class_spells.json",
    )
    parser.add_argument(
        "--spells-json",
        type=Path,
        default=Path("itemscraper/transformed_spells.json"),
        help="Path to transformed_spells.json",
    )
    parser.add_argument(
        "--constants",
        type=Path,
        help="Constants file (defaults to the one for --game-version)",
    )
    parser.add_argument(
        "--game-version",
        default="dofus3",
        choices=sorted(CONDITIONAL_ROWS_BY_VERSION),
        help="Which client the by-hand conditional rows were read from",
    )
    parser.add_argument(
        "--tag",
        default=None,
        help="Raw folder under itemscraper/raw/ for the bomb table and Dofus 2 spell levels",
    )
    args = parser.parse_args(argv)
    if args.constants is None:
        args.constants = Path("fashionistapulp/fashionistapulp") / CONSTANTS_BY_VERSION[args.game_version]
    return args


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _build_spell_lookup(all_spells: Sequence[Mapping[str, Any]]) -> Dict[int, Mapping[str, Any]]:
    lookup: Dict[int, Mapping[str, Any]] = {}
    for spell in all_spells:
        try:
            ankama_id = int(spell.get("ankama_id"))
        except (TypeError, ValueError):
            continue
        if ankama_id <= 0:
            continue
        lookup[ankama_id] = spell
    return lookup


def _apply_stackable_damage(
    damage_template: Optional[Mapping[str, Any]],
    level_requirements: Sequence[int],
    non_crit: List[List[str]],
    crit: Optional[List[List[str]]],
    elements: List[str],
    steals: Optional[List[bool]],
    heals: Optional[List[bool]],
    counts_its_own_target: bool = False,
    declared_cap: Optional[int] = None,
) -> Optional[List[Tuple[str, List[int]]]]:
    if not damage_template:
        return None
    stack_info = damage_template.get("stackable_damage")
    if not stack_info or len(non_crit) != 1 or not elements:
        return None
    per_stack = stack_info.get("per_stack") or []
    if len(per_stack) != len(level_requirements):
        return None
    caps = stack_info.get("max_stacks") or []
    if len(caps) < len(level_requirements):
        caps = caps + [None] * (len(level_requirements) - len(caps))
    stack_cap = 0
    for cap in caps:
        if cap and cap > stack_cap:
            stack_cap = cap
    if declared_cap and 1 < declared_cap < stack_cap:
        stack_cap = declared_cap
    if stack_cap <= 0 and not counts_its_own_target:
        return None
    base_non_crit = non_crit[0]
    base_crit = crit[0] if crit else None
    default_element = elements[0]
    default_steal = steals[0] if steals else False
    default_heal = heals[0] if heals else False

    def stacked(base_literals: List[str], stack_count: int) -> List[str]:
        out: List[str] = []
        for level_idx, base_literal in enumerate(base_literals):
            delta_single = per_stack[level_idx] or 0
            if delta_single == 0:
                out.append(base_literal)
                continue
            cap = caps[level_idx] if level_idx < len(caps) else None
            effective_stack = min(stack_count, cap) if cap else stack_count
            min_val, max_val = _parse_damage_literal(base_literal)
            delta_total = delta_single * effective_stack
            out.append(_format_damage_literal(min_val + delta_total, max_val + delta_total))
        return out

    first_stack = 1 if counts_its_own_target else 0
    if first_stack:
        non_crit[0] = stacked(base_non_crit, first_stack)
        if base_crit is not None and crit is not None:
            crit[0] = stacked(base_crit, first_stack)
    aggregates: List[Tuple[str, List[int]]] = [(f"Stack {first_stack}", [0])]
    for stack_count in range(first_stack + 1, stack_cap + 1):
        non_crit.append(stacked(base_non_crit, stack_count))
        if base_crit is not None and crit is not None:
            crit.append(stacked(base_crit, stack_count))
        elements.append(default_element)
        if steals is not None:
            steals.append(default_steal)
        if heals is not None:
            heals.append(default_heal)
        aggregates.append((f"Stack {stack_count}", [len(non_crit) - 1]))
    return aggregates


def _expand_multi_row_stackable_damage(
    rows: List[Dict[str, Any]],
    crit_rows: List[Dict[str, Any]],
    stack_info: Mapping[str, Any],
    level_count: int,
    stack_cap_override: Optional[int] = None,
) -> Tuple[Optional[List[str]], int]:
    if not rows or not stack_info or level_count <= 0:
        return None, 0
    per_stack = list(stack_info.get("per_stack") or [])
    if len(per_stack) != level_count:
        return None, 0
    floor = 0 if stack_info.get("one_stack") else 1
    if stack_cap_override and stack_cap_override > 1:
        stack_cap = stack_cap_override
        effective_caps = [stack_cap] * level_count
    else:
        caps = list(stack_info.get("max_stacks") or [])
        if len(caps) < level_count:
            caps = caps + [caps[-1] if caps else None] * (level_count - len(caps))
        stack_cap = 0
        for cap in caps:
            if cap and cap > stack_cap:
                stack_cap = cap
        if stack_cap <= floor:
            return None, 0
        effective_caps = [cap or stack_cap for cap in caps[:level_count]]
    if stack_cap <= floor:
        return None, 0

    base_rows = list(rows)
    base_crit_rows = list(crit_rows or [])

    def _clone_row(source: Mapping[str, Any], stack_count: int) -> Dict[str, Any]:
        cloned: Dict[str, Any] = dict(source)
        ranges = list(source.get("ranges") or [])
        new_ranges: List[str] = []
        for idx, literal in enumerate(ranges):
            if idx >= level_count:
                new_ranges.append(str(literal))
                continue
            single = per_stack[idx] if idx < len(per_stack) and per_stack[idx] is not None else 0
            if not single:
                new_ranges.append(str(literal))
                continue
            delta = single * min(stack_count, effective_caps[idx])
            if not delta:
                new_ranges.append(str(literal))
                continue
            min_val, max_val = _parse_damage_literal(str(literal))
            new_ranges.append(_format_damage_literal(min_val + delta, max_val + delta))
        cloned["ranges"] = new_ranges
        group = cloned.get("best_element_group")
        if group is not None:
            cloned["best_element_group"] = f"{group}-stack{stack_count}"
        return cloned

    for stack_count in range(1, stack_cap + 1):
        for row in base_rows:
            rows.append(_clone_row(row, stack_count))
        if base_crit_rows:
            for row in base_crit_rows:
                crit_rows.append(_clone_row(row, stack_count))

    labels = stack_info.get("labels")
    if labels and len(labels) >= stack_cap + 1:
        stack_labels = [str(label) for label in labels[: stack_cap + 1]]
    else:
        stack_labels = [f"Stack {count}" for count in range(stack_cap + 1)]
    return stack_labels, stack_cap


def _prefix_stack_labels(
    aggregates: Optional[List[Tuple[str, List[int]]]],
    base_row_block: int,
    stack_labels: Optional[Sequence[str]],
) -> Optional[List[Tuple[str, List[int]]]]:
    if not aggregates or not stack_labels or base_row_block <= 0:
        return aggregates
    total_stack_rows = base_row_block * len(stack_labels)
    updated: List[Tuple[str, List[int]]] = []
    for label, indexes in aggregates:
        new_label = label
        if indexes:
            idx = indexes[0]
            if idx < total_stack_rows:
                stack_idx = idx // base_row_block
                if stack_idx > 0 and stack_idx < len(stack_labels):
                    prefix = stack_labels[stack_idx]
                    if label:
                        new_label = f"{prefix} - {label}"
                    else:
                        new_label = prefix
        updated.append((new_label, indexes))
    return updated


def _stack_rows_land_together(
    spell: Mapping[str, Any],
    block_rows: Sequence[Mapping[str, Any]],
) -> bool:
    """True when a stack's rows all land on the cast, one per element."""
    if len(block_rows) < 2 or spell.get("ankama_id") in ONE_ELEMENT_FACES:
        return False
    situations = {row.get("situation") for row in block_rows}
    triggers = {row.get("triggers") for row in block_rows}
    elements = [row.get("element") for row in block_rows]
    if (None in situations or len(situations) != 1 or len(triggers) != 1
            or not _lands_on_cast(next(iter(triggers)))
            or len(set(elements)) != len(elements)):
        return False
    if any(row.get("heals") or row.get("delay") or row.get("best_element_group")
           for row in block_rows):
        return False
    return _drawn_groups(spell, block_rows, critical=False) == {}


def _build_stack_row_aggregates(
    stack_row_block: int,
    base_row_count: int,
    stack_labels: Sequence[str],
    together: bool = False,
) -> Optional[List[Tuple[str, List[int]]]]:
    if stack_row_block <= 0 or base_row_count <= 0 or not stack_labels:
        return None
    aggregates: List[Tuple[str, List[int]]] = []
    stacks = min(len(stack_labels), (base_row_count + stack_row_block - 1) // stack_row_block)
    for stack_idx in range(stacks):
        start = stack_idx * stack_row_block
        label = stack_labels[stack_idx]
        if not label:
            label = f"Stack {stack_idx}"
        if together:
            aggregates.append((label, list(range(start, min(start + stack_row_block,
                                                            base_row_count)))))
            continue
        for offset in range(stack_row_block):
            row_idx = start + offset
            if row_idx >= base_row_count:
                break
            display = label if offset == 0 else ""
            aggregates.append((display, [row_idx]))
    return aggregates


def _prepare_mp_stackable_damage(
    spell: Mapping[str, Any],
    damage_template: MutableMapping[str, Any],
    level_count: int,
) -> Optional[Dict[str, Any]]:
    if level_count <= 0 or not isinstance(damage_template, MutableMapping):
        return None
    if damage_template.get("stackable_damage"):
        return None
    spec = _detect_mp_damage_stack_spec(spell, level_count)
    if not spec:
        return None
    damage_template["stackable_damage"] = {
        "per_stack": spec["per_stack"],
        "max_stacks": spec["max_stacks"],
    }
    return spec


def _detect_mp_damage_stack_spec(spell: Mapping[str, Any], level_count: int) -> Optional[Dict[str, Any]]:
    if level_count <= 0:
        return None
    levels = sorted(
        spell.get("levels") or [],
        key=lambda lvl: ((lvl.get("grade") or 0), (lvl.get("level_id") or 0)),
    )
    if len(levels) < level_count:
        return None
    owner_id = spell.get("ankama_id")
    quote = MP_STACKS_FROM_THE_CARD.get(owner_id)
    if quote is not None and quote.lower() not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; its damage was made to grow with the MP "
                         "used this turn on that sentence" % (owner_id, quote))
    per_stack: List[int] = []
    for idx in range(level_count):
        effect = (_card_mp_damage_effect(levels[idx], owner_id) if quote is not None
                  else _mp_damage_effect_for_level(levels[idx], owner_id))
        if not effect:
            return None
        try:
            value = int(effect.get("value"))
        except (TypeError, ValueError):
            value = 0
        per_stack.append(value)
    if not any(value > 0 for value in per_stack):
        return None
    stack_cap = _infer_mp_stack_cap(levels)
    if stack_cap is None:
        stack_cap = DEFAULT_MP_DAMAGE_STACK_CAP
    if stack_cap <= 0:
        return None
    return {
        "per_stack": per_stack,
        "max_stacks": [stack_cap] * level_count,
        "labels": [f"{count} MP used this turn" for count in range(stack_cap + 1)],
    }


def _prepare_base_damage_stackable_damage(
    spell: Mapping[str, Any],
    damage_template: MutableMapping[str, Any],
    level_count: int,
) -> Optional[Dict[str, Any]]:
    if level_count <= 0 or not isinstance(damage_template, MutableMapping):
        return None
    if damage_template.get("stackable_damage"):
        return None
    normal_rows = damage_template.get("normal") or []
    if not normal_rows:
        return None
    spec = _detect_base_damage_stack_spec(spell, level_count)
    if not spec:
        return None
    damage_template["stackable_damage"] = {
        "per_stack": spec["per_stack"],
        "max_stacks": spec["max_stacks"],
    }
    return spec


def _detect_base_damage_stack_spec(
    spell: Mapping[str, Any],
    level_count: int,
) -> Optional[Dict[str, Any]]:
    if level_count <= 0:
        return None
    try:
        owner_id = int(spell.get("ankama_id"))
    except (TypeError, ValueError):
        return None
    levels = sorted(
        spell.get("levels") or [],
        key=lambda lvl: ((lvl.get("grade") or 0), (lvl.get("level_id") or 0)),
    )
    if len(levels) < level_count:
        return None
    per_stack: List[int] = []
    max_stacks: List[Optional[int]] = []
    stack_cap = 0
    for idx in range(level_count):
        level = levels[idx]
        effect = _self_base_damage_effect(level, owner_id)
        if not effect:
            return None
        try:
            value = int(effect.get("value"))
        except (TypeError, ValueError):
            value = 0
        per_stack.append(value)
        try:
            cap_value = int(level.get("max_stack"))
        except (TypeError, ValueError):
            cap_value = None
        if cap_value and cap_value > 1:
            stack_cap = max(stack_cap, cap_value)
            max_stacks.append(cap_value)
        else:
            max_stacks.append(None)
    if stack_cap <= 1:
        return None
    if not any(value > 0 for value in per_stack):
        return None
    return {"per_stack": per_stack, "max_stacks": max_stacks}


def _self_base_damage_effect(level: Mapping[str, Any], owner_id: int) -> Optional[Mapping[str, Any]]:
    for effect in level.get("effects", []):
        if effect.get("effect_id") != MP_DAMAGE_EFFECT_ID:
            continue
        dice = effect.get("dice") or {}
        try:
            linked_id = int(dice.get("min"))
        except (TypeError, ValueError):
            continue
        if linked_id != owner_id:
            continue
        triggers = (effect.get("triggers") or "").upper()
        if MP_DAMAGE_TRIGGER_TOKEN in triggers:
            continue
        try:
            value = int(effect.get("value"))
        except (TypeError, ValueError):
            value = None
        if not value or value <= 0:
            continue
        return effect
    return None


def _card_mp_damage_effect(level: Mapping[str, Any], owner_id: Any) -> Mapping[str, Any]:
    """The one tooltip boost per MP used this turn of a listed spell, alike in its critical rows."""
    shapes = []
    for key in ("effects", "critical_effects"):
        boosts = _own_base_damage_boosts(level.get(key), owner_id)
        triggers = str(boosts[0].get("triggers") or "") if len(boosts) == 1 else ""
        if (len(boosts) != 1 or not _client_only(boosts[0]) or boosts[0].get("delay")
                or boosts[0].get("duration") != 1 or boosts[0].get("target_mask") != "C"
                or not (triggers == "I" or MP_DAMAGE_TRIGGER_TOKEN in triggers.upper())
                or not isinstance(boosts[0].get("value"), int) or boosts[0]["value"] <= 0):
            shapes.append(None)
        else:
            shapes.append(boosts[0])
    if None in shapes or shapes[0]["value"] != shapes[1]["value"]:
        raise SystemExit("spell %s: its rows no longer hold the one tooltip boost its card "
                         "counts per MP used this turn" % owner_id)
    return shapes[0]


def _mp_damage_effect_for_level(level: Mapping[str, Any], owner_id: Any) -> Optional[Mapping[str, Any]]:
    for effect in level.get("effects", []):
        if effect.get("effect_id") != MP_DAMAGE_EFFECT_ID:
            continue
        triggers = (effect.get("triggers") or "").upper()
        if MP_DAMAGE_TRIGGER_TOKEN not in triggers:
            continue
        dice = effect.get("dice") or {}
        linked_id = dice.get("min")
        if linked_id not in (owner_id, None):
            continue
        return effect
    return None


def _infer_mp_stack_cap(levels: Sequence[Mapping[str, Any]]) -> Optional[int]:
    for level in levels:
        try:
            stack_value = int(level.get("max_stack"))
        except (TypeError, ValueError):
            stack_value = None
        if stack_value and stack_value > 1:
            return stack_value
    return None


def _apply_custom_stack_labels(
    aggregates: Sequence[Tuple[str, List[int]]],
    labels: Sequence[Optional[str]],
) -> List[Tuple[str, List[int]]]:
    updated: List[Tuple[str, List[int]]] = []
    for idx, aggregate in enumerate(aggregates):
        label = aggregate[0]
        if idx < len(labels):
            replacement = labels[idx]
            if replacement:
                label = str(replacement)
        updated.append((label, aggregate[1]))
    return updated

def build_spell_map(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]]) -> Dict[str, List[SpellEntry]]:
    breed_lookup = _build_breed_lookup(class_data)
    books = _class_books(class_data)
    spell_lookup = _build_spell_lookup(all_spells)
    spells_by_class: Dict[str, List[SpellEntry]] = {
        cls: [] for cls in CHARACTER_CLASSES if cls in breed_lookup.values()}

    for spell in sorted(all_spells, key=_sort_key):
        converted = convert_spell(spell, spell_lookup=spell_lookup)
        if not converted:
            continue
        matched_classes = {class_name for class_name in _classes_for_spell(spell, breed_lookup)
                           if class_name in spells_by_class
                           and (class_name not in books
                                or spell.get("ankama_id") in books[class_name])}
        if matched_classes and converted.draw_problem:
            print("Warning: %s (%s) rolls a chance on its damage rows and is summed "
                  "as usual: %s" % (converted.name, converted.ankama_id,
                                    converted.draw_problem), file=sys.stderr)
        if matched_classes and converted.delay_problem:
            print("Warning: %s (%s) lands some damage later and is summed as "
                  "usual: %s" % (converted.name, converted.ankama_id,
                                 converted.delay_problem), file=sys.stderr)
        if matched_classes and converted.trigger_problem:
            raise RuntimeError("%s (%s): %s" % (converted.name, converted.ankama_id,
                                                converted.trigger_problem))
        if matched_classes and converted.boost_problem:
            raise SystemExit("%s (%s): %s" % (converted.name, converted.ankama_id,
                                              converted.boost_problem))
        if matched_classes and converted.counter_problem:
            raise SystemExit("%s (%s): %s" % (converted.name, converted.ankama_id,
                                              converted.counter_problem))
        if matched_classes:
            converted = _first_grade_when_one_level_opens_them(converted)
            for class_name in matched_classes:
                spells_by_class[class_name].append(replace(converted))

    for class_name in spells_by_class:
        spells_by_class[class_name].sort(key=lambda entry: (entry.order, entry.ankama_id))

    default_entries = _select_named_defaults(all_spells, spell_lookup)
    extras = _extract_default_entries(class_data, spell_lookup)
    if extras:
        default_entries = _merge_spell_lists(default_entries, extras)
    if not default_entries:
        default_entries = extras
    spells_by_class = {"default": default_entries, **spells_by_class}
    _prune_missing_links(spells_by_class)
    return spells_by_class


def _client_only(effect: Mapping[str, Any]) -> bool:
    return bool((effect.get("flags") or 0) & CLIENT_ONLY_FLAG
                or effect.get("effect_uid") in CLIENT_ONLY_EFFECTS)


def _ungated(mask: Any) -> bool:
    """True for a target mask of plain letters, no state, life or id test."""
    tokens = [token for token in str(mask or "").split(",") if token]
    return bool(tokens) and all(len(token) == 1 and token.isalpha() for token in tokens)


def _on_direct_damage(triggers: Any) -> bool:
    codes = {code for code in str(triggers or "").split("|") if code}
    return bool(codes) and codes <= DIRECT_DAMAGE_TRIGGERS


def _lands_a_hit_now(effect: Mapping[str, Any]) -> bool:
    metadata = effect.get("effect_metadata") or {}
    text = ((metadata.get("description") or {}).get("en") or "").lower()
    element = (ELEMENT_ID_TO_TOKEN.get(effect.get("effect_element"))
               or any(word in text for word in BEST_ELEMENT_DESCRIPTION_TOKENS))
    return (metadata.get("category") == 2 and bool(element) and "heal" not in text
            and effect.get("triggers") == "I" and not effect.get("delay")
            and bool(SpellTransformer._format_range(effect.get("dice"))))


def _damage_taken_row(effect: Mapping[str, Any]) -> bool:
    return (effect.get("effect_id") == DAMAGE_TAKEN_EFFECT_ID
            and _ungated(effect.get("target_mask"))
            and "A" in str(effect.get("target_mask")).split(",")
            and _on_direct_damage(effect.get("triggers"))
            and not effect.get("delay")
            and not effect.get("random")
            and bool(effect.get("effect_trigger_duration") or effect.get("duration")))


def _raises_damage_taken(effect: Mapping[str, Any]) -> bool:
    """A row multiplying what any enemy it lands on takes from the caster's hits."""
    return _damage_taken_row(effect) and not _client_only(effect)


def _damage_taken_at(level: Mapping[str, Any], carrier_id: Any,
                     critical: bool = False) -> Optional[Tuple[int, bool, Mapping[str, Any]]]:
    """(percent, ends on the next hit, row) one level puts on the enemy, or None."""
    effects = level.get("critical_effects" if critical else "effects") or []
    rows = [effect for effect in effects if _raises_damage_taken(effect)]
    if not rows:
        return None
    if len(rows) > 1:
        raise RuntimeError("spell %s puts %d damage taken rows on one enemy"
                           % (carrier_id, len(rows)))
    # The best turn raises only the hits after the cast
    if any(_lands_a_hit_now(effect) for effect in effects[effects.index(rows[0]) + 1:]):
        raise RuntimeError("spell %s raises the damage taken before its own hit" % carrier_id)
    ends = any(effect.get("effect_id") == REMOVES_SPELL_EFFECTS_EFFECT_ID
               and effect.get("value") == carrier_id
               and _on_direct_damage(effect.get("triggers"))
               and not _client_only(effect)
               for effect in effects)
    return int((rows[0].get("dice") or {}).get("min") or 0), ends, rows[0]


def _placed_carriers(level: Mapping[str, Any], spell_lookup: Mapping[int, Mapping[str, Any]]
                     ) -> List[Tuple[Mapping[str, Any], Mapping[str, Any], str]]:
    """(placed spell, its level, when its rows land) for each thing the level places."""
    out = []
    for effect in level.get("effects") or []:
        effect_id = effect.get("effect_id")
        if effect_id not in PLACED_BY_EFFECT:
            continue
        dice = effect.get("dice") or {}
        child_id = (BOMB_SPELLS.get(dice.get("min")) if effect_id == BOMB_EFFECT_ID
                    else dice.get("min"))
        when = ("state" if STATE_IN_TARGET_MASK.findall(str(effect.get("target_mask") or ""))
                else PLACED_BY_EFFECT[effect_id][1])
        child = spell_lookup.get(child_id)
        for child_level in (child or {}).get("levels") or []:
            if child_level.get("grade") == dice.get("max"):
                out.append((child, child_level, when))
    return out


def _cast_at_once(level: Mapping[str, Any], spell_lookup: Mapping[int, Mapping[str, Any]],
                  key: str = "effects") -> List[Tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """(spell, its level) for each spell the level casts on cast where it aims at enemies."""
    out = []
    for effect in level.get(key) or []:
        # A token starting with * tests the caster, not the target
        letters = {token for token in str(effect.get("target_mask") or "").split(",")
                   if token and not token.startswith("*")}
        if (effect.get("effect_id") not in CASTS_A_SPELL_EFFECT_IDS
                or effect.get("triggers") != "I" or effect.get("delay")
                or effect.get("random") or _client_only(effect)
                or "A" not in letters or not letters <= EVERY_FIGHTER_MASK_LETTERS):
            continue
        dice = effect.get("dice") or {}
        child = spell_lookup.get(dice.get("min"))
        for child_level in (child or {}).get("levels") or []:
            if child_level.get("grade") == dice.get("max"):
                out.append((child, child_level))
    return out


def _raises_the_owner_now(child_level: Mapping[str, Any], owner_id: Any) -> bool:
    return any(effect.get("effect_id") == MP_DAMAGE_EFFECT_ID
               and (effect.get("dice") or {}).get("min") == owner_id
               and str(effect.get("target_mask") or "") == "C"
               and effect.get("triggers") == "I" and not effect.get("delay")
               and not _client_only(effect) and (effect.get("value") or 0) > 0
               for effect in child_level.get("effects") or [])


def _zone_cells(effect: Mapping[str, Any]) -> str:
    return _zone_signature(effect.get("zone")) or RAW_ZONES.get(effect.get("effect_uid"), "")


def _counted_before_the_hit(effects: Sequence[Mapping[str, Any]],
                            spell_lookup: Mapping[int, Mapping[str, Any]], owner_id: Any) -> bool:
    hits = [effect for effect in effects if _lands_a_hit_now(effect)]
    if not hits or not all("A" in str(hit.get("target_mask") or "").split(",") for hit in hits):
        return False
    for effect in effects[:effects.index(hits[0])]:
        cells = _zone_cells(effect)
        if not cells or any(_zone_cells(hit) != cells for hit in hits):
            continue
        if any(_raises_the_owner_now(child_level, owner_id)
               for _, child_level in _cast_at_once({"effects": [effect]}, spell_lookup)):
            return True
    return False


def _counts_its_own_target(spell: Mapping[str, Any],
                           spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]) -> bool:
    """True when every level raises its own damage once per target in its area before it hits."""
    levels = spell.get("levels") or []
    if not spell_lookup or not levels:
        return False
    owner_id = spell.get("ankama_id")
    return all(_counted_before_the_hit(level.get(key) or [], spell_lookup, owner_id)
               for level in levels for key in ("effects", "critical_effects")
               if key == "effects" or level.get(key))


def _cast_carriers(spell: Mapping[str, Any], level: Mapping[str, Any],
                   spell_lookup: Mapping[int, Mapping[str, Any]]
                   ) -> List[Tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """The spell a level casts to put the damage taken its own row only shows in the tooltip."""
    shown = [effect for effect in level.get("effects") or []
             if _damage_taken_row(effect) and _client_only(effect)]
    if not shown:
        return []

    def carrying(key):
        return {(child.get("ankama_id"), child_level.get("grade")): (child, child_level)
                for child, child_level in _cast_at_once(level, spell_lookup, key)
                if _damage_taken_at(child_level, child.get("ankama_id")) is not None}

    found = carrying("effects")
    if level.get("critical_hit_probability") and set(carrying("critical_effects")) != set(found):
        raise RuntimeError("spell %s casts other damage taken on a critical hit"
                           % spell.get("ankama_id"))
    percent = int((shown[0].get("dice") or {}).get("min") or 0)
    for child, child_level in found.values():
        if _damage_taken_at(child_level, child.get("ankama_id"))[0] != percent:
            raise RuntimeError("spell %s shows x%d%% damage taken and casts another percent"
                               % (spell.get("ankama_id"), percent))
    return list(found.values())


def damage_taken_entry(spell: Mapping[str, Any],
                       spell_lookup: Optional[Mapping[int, Mapping[str, Any]]] = None
                       ) -> Optional[Dict[str, Any]]:
    """What a cast multiplies one enemy's damage taken by, per spell level, or None."""
    levels = spell.get("levels") or []
    requirements = spell.get("level_requirements") or []
    if not levels or len(levels) != len(requirements):
        return None
    percents: List[int] = []
    stacks: List[Optional[int]] = []
    ends: List[bool] = []
    placed: List[Optional[str]] = []
    text = None
    for level in levels:
        found = None
        carriers = ([(spell, level, None)] + _placed_carriers(level, spell_lookup or {})
                    + [(child, child_level, None) for child, child_level
                       in _cast_carriers(spell, level, spell_lookup or {})])
        for carrier, carrier_level, when in carriers:
            carrier_id = carrier.get("ankama_id")
            taken = _damage_taken_at(carrier_level, carrier_id)
            if taken is None:
                continue
            if found is not None:
                raise RuntimeError("spell %s puts damage taken rows from two spells"
                                   % spell.get("ankama_id"))
            if carrier_level.get("critical_hit_probability"):
                critical = _damage_taken_at(carrier_level, carrier_id, critical=True)
                if critical is None or critical[:2] != taken[:2]:
                    raise RuntimeError("spell %s puts other damage taken on a critical hit"
                                       % carrier_id)
            cap = carrier_level.get("max_stack") or 0
            found = (taken[0], cap if cap > 0 else None, taken[1], when)
            text = text or ((taken[2].get("effect_metadata") or {}).get("description"))
        percents.append(found[0] if found else 0)
        stacks.append(found[1] if found else None)
        ends.append(found[2] if found else False)
        placed.append(found[3] if found else None)
    if not any(percents):
        return None
    entry: Dict[str, Any] = {
        "spell_id": spell.get("ankama_id"),
        "name": pick_name(spell),
        "levels": [int(level) for level in requirements],
        "casting": _casting(spell, len(requirements)),
        "percent": percents,
        "stacks": stacks,
    }
    if any(ends):
        entry["ends_on_hit"] = ends
    if any(placed):
        entry["placed"] = placed
    if text:
        entry["text"] = dict(text)
    return entry


def build_damage_taken_map(class_data: Mapping[str, Any],
                           all_spells: Sequence[Mapping[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """{class: [damage_taken_entry]} over the class spells."""
    breed_lookup = _build_breed_lookup(class_data)
    spell_lookup = _build_spell_lookup(all_spells)
    out: Dict[str, List[Dict[str, Any]]] = {}
    for spell in sorted(all_spells, key=_sort_key):
        classes = _classes_for_spell(spell, breed_lookup)
        if not classes:
            continue
        entry = damage_taken_entry(spell, spell_lookup)
        if entry is None:
            continue
        for class_name in classes:
            out.setdefault(class_name, []).append(dict(entry))
    return out


def build_counter_moves_map(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]],
                            spells_by_class: Mapping[str, Sequence[SpellEntry]]
                            ) -> Dict[str, List[Dict[str, Any]]]:
    """{class: [entry]} of the class spells outside DAMAGE_SPELLS that move a counter a DAMAGE_SPELLS row or cost reads."""
    breed_lookup = _build_breed_lookup(class_data)
    books = _class_books(class_data)
    spell_lookup = _build_spell_lookup(all_spells)
    known = {class_name: {entry.ankama_id for entry in entries}
             for class_name, entries in spells_by_class.items()}
    read = {class_name: {entry.counter["id"] for entry in entries
                         if entry.counter and set(entry.counter) & {"faces", "buffs", "ap"}}
            for class_name, entries in spells_by_class.items()}
    out: Dict[str, List[Dict[str, Any]]] = {}
    for spell in sorted(all_spells, key=_sort_key):
        requirements = spell.get("level_requirements") or []
        classes = {class_name for class_name in _classes_for_spell(spell, breed_lookup)
                   if read.get(class_name)
                   and (class_name not in books or spell.get("ankama_id") in books[class_name])
                   and spell.get("ankama_id") not in known[class_name]}
        if not classes or len(spell.get("levels") or []) != len(requirements):
            continue
        moved = {int(counter) for level in spell.get("levels") or []
                 for counter, _step, _gates in _counter_steps(spell.get("ankama_id"), level,
                                                              spell_lookup)}
        classes = {class_name for class_name in classes if moved and moved <= read[class_name]}
        if not classes:
            continue
        counter = _turn_counter(spell, [], [], len(requirements), spell_lookup, {})
        if not counter or not counter.get("moves"):
            continue
        entry = {"spell_id": spell.get("ankama_id"), "name": pick_name(spell),
                 "levels": [int(level) for level in requirements],
                 "casting": _casting(spell, len(requirements)),
                 "counter": counter}
        for class_name in classes:
            out.setdefault(class_name, []).append(dict(entry))
    return out


def build_ap_back_map(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]],
                      game_version: str, spells_by_class: Mapping[str, Sequence[SpellEntry]],
                      dofus2_rows: Sequence[Mapping[str, Any]] = (), needs_hold: bool = False,
                      late_runs: bool = False
                      ) -> Tuple[Dict[str, Any], Dict[str, List[Dict[str, Any]]], Dict[str, List[Dict[str, Any]]]]:
    """({class: AP its casts give back}, {class: spells with AP not counted}, {class: spells leaving a state unsure}), the spells outside DAMAGE_SPELLS with their own casting.

    Run it last: the Dofus 2 rows lend their zones to all_spells.
    """
    try:
        from . import ap_given_back
    except ImportError:
        import ap_given_back
    tables, not_counted, unsure = ap_given_back.read(class_data, all_spells, game_version,
                                                     spells_by_class, dofus2_rows, needs_hold, late_runs)
    spell_lookup = _build_spell_lookup(all_spells)
    for class_name, table in tables.items():
        ranks = {entry.ankama_id: len(entry.level_requirements)
                 for entry in spells_by_class.get(class_name) or []}
        for entry in table["spells"]:
            spell = spell_lookup[entry["spell_id"]]
            levels = [int(level) for level in spell.get("level_requirements") or []]
            if len(entry["steps"]) != ranks.get(entry["spell_id"], len(levels)):
                raise SystemExit("spell %s: its AP is read at %d ranks, its damage at another number"
                                 % (entry["spell_id"], len(entry["steps"])))
            if entry["spell_id"] not in ranks:
                entry["levels"] = levels
                entry["casting"] = _casting(spell, len(levels))
                states = _mask_states(spell, spell_lookup) if MASK_STATES else None
                if states:
                    entry["caster_states"] = states
    return tables, not_counted, unsure


def build_caster_gauges(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]],
                        game_version: str, known_by_class: Mapping[str, Set[Any]]) -> Dict[str, Dict[str, Any]]:
    """{class: what it reads on its caster through a turn}, as caster_gauges.read."""
    try:
        from . import caster_gauges
    except ImportError:
        import caster_gauges
    return caster_gauges.read(_class_books(class_data), all_spells, game_version, known_by_class, _casting)


def leave_out_the_gauge_ap(not_counted: Dict[str, List[Dict[str, Any]]], gauges: Mapping[str, Mapping[str, Any]]) -> None:
    """Takes from not_counted the spells whose AP a gauge tells."""
    for class_name, gauge in gauges.items():
        left = [entry for entry in not_counted.pop(class_name, ()) if entry["spell_id"] not in gauge.get("gives_ap", ())]
        if left:
            not_counted[class_name] = left


def mark_the_carriers(spells_by_class: Mapping[str, Sequence[SpellEntry]], gauges: Mapping[str, Mapping[str, Any]],
                      all_spells: Sequence[Mapping[str, Any]]) -> None:
    """Hangs on the throws of a class with a pick up the carried target they ask for and let go of."""
    try:
        from . import caster_gauges
    except ImportError:
        import caster_gauges
    by_id = {spell.get("ankama_id"): spell for spell in all_spells}
    for class_name, gauge in gauges.items():
        if gauge["reads"] == caster_gauges.DRINK:
            for entry in spells_by_class[class_name]:
                entry.caster_states = entry.caster_states or caster_gauges.carrying(by_id[entry.ankama_id])


def build_removal_marks(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]],
                        game_version: str, known_by_class: Mapping[str, Set[Any]],
                        spells_by_class: Optional[Mapping[str, Sequence[SpellEntry]]] = None
                        ) -> Dict[str, Dict[str, Any]]:
    """{class: its marks set off by a removal or a move}, as removal_marks.read."""
    try:
        from . import removal_marks
    except ImportError:
        import removal_marks
    by_id = {spell.get("ankama_id"): spell for spell in all_spells}
    placed, stacks = {}, {}
    for entries in (spells_by_class or {}).values():
        for entry in entries:
            rows = sorted(index for index, trigger in (entry.conditional or {}).items() if trigger == removal_marks.TRAP)
            hits = rows and removal_marks.trap_hits(by_id[entry.ankama_id], rows)
            if hits:
                placed[entry.ankama_id] = hits
            labels = [label for label, _indexes in entry.aggregates or []]
            if len(labels) > 1 and labels == [removal_marks.STACK_LABEL % stack for stack in range(len(labels))]:
                stacks[entry.ankama_id] = [list(indexes) for _label, indexes in entry.aggregates]
    return removal_marks.read(_class_books(class_data), all_spells, game_version, known_by_class,
                              CONDITIONAL_ROWS, ELEMENT_ID_TO_TOKEN, _casting, placed, stacks)


def build_card_hands(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]],
                     game_version: str, known_by_class: Mapping[str, Set[Any]]) -> Dict[str, Dict[str, Any]]:
    """{class: the cards its casts draw and play}, as card_hands.read."""
    try:
        from . import card_hands
    except ImportError:
        import card_hands
    return card_hands.read(_class_books(class_data), all_spells, game_version, known_by_class)


def build_elemental_states(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]],
                           game_version: str, known_by_class: Mapping[str, Set[Any]],
                           ap_back: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """{class: the elemental states its casts put on their target}, as elemental_states.read."""
    try:
        from . import elemental_states
    except ImportError:
        import elemental_states
    return elemental_states.read(_class_books(class_data), all_spells, game_version, known_by_class,
                                 ap_back, ELEMENT_ID_TO_TOKEN)


# "*V50": the caster has less than 50% of its HP, "*v50" 50% or more
CASTER_LIFE_GATE = re.compile(r"^\*([vV])(\d+)$")


def _mask_tokens(effect: Mapping[str, Any]) -> List[str]:
    return [token.strip() for token in str(effect.get("target_mask") or "").split(",")
            if token.strip()]


def _hp_share_on_enemies(effect: Mapping[str, Any]) -> Optional[str]:
    """The HP share kind of a row landing on enemies, else None."""
    kind = hp_share_of(effect.get("effect_metadata"), effect.get("effect_id"))
    if not kind or "A" not in _mask_tokens(effect):
        return None
    return kind


def _hits_enemies_with_a_hp_share(spell: Mapping[str, Any]) -> bool:
    return any(_hp_share_on_enemies(effect)
               for level in spell.get("levels") or []
               for key in ("effects", "critical_effects")
               for effect in level.get(key) or [])


def _hp_share_hit(effect: Mapping[str, Any], spell_id: Any) -> Optional[Tuple[Any, ...]]:
    """(kind, element, gate, percent) of a row dealing enemies a share of a life, else None."""
    kind = _hp_share_on_enemies(effect)
    if not kind:
        return None
    element = ELEMENT_ID_TO_TOKEN.get(effect.get("effect_element"))
    if not element:
        raise RuntimeError("spell %s deals a share of HP in no element" % spell_id)
    if _lands_on_cast(effect.get("triggers")) and effect.get("delay"):
        print("Warning: spell %s deals a share of HP %s turn(s) after the cast, not counted"
              % (spell_id, effect.get("delay")), file=sys.stderr)
        return None
    if not _lands_on_cast(effect.get("triggers")):
        raise RuntimeError("spell %s deals a share of HP on trigger %s, delay %s"
                           % (spell_id, effect.get("triggers"), effect.get("delay")))
    gate = None
    for token in _mask_tokens(effect):
        if len(token) == 1 and token.isalpha():
            continue
        match = CASTER_LIFE_GATE.match(token)
        if not match or gate is not None:
            raise RuntimeError("spell %s deals a share of HP behind %s, which no "
                               "gate reads" % (spell_id, effect.get("target_mask")))
        gate = ("caster_below" if match.group(1) == "V" else "caster_at_least",
                int(match.group(2)))
    return kind, element, gate, SpellTransformer._format_range(effect.get("dice") or {}) or "0"


def _hp_share_rows(spell: Mapping[str, Any], critical: bool) -> List[Dict[str, Any]]:
    """Rows of the hits a share of a life total deals to enemies, one value per level."""
    levels = spell.get("levels") or []
    rows: List[Dict[str, Any]] = []
    by_key: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
    for level_idx, level in enumerate(levels):
        seen: Dict[Tuple[Any, ...], int] = {}
        for effect in level.get("critical_effects" if critical else "effects") or []:
            hit = _hp_share_hit(effect, spell.get("ankama_id"))
            if hit is None:
                continue
            kind, element, gate, percent = hit
            shape = (kind, element, effect.get("target_mask"))
            rank = seen.get(shape, 0)
            seen[shape] = rank + 1
            row = by_key.get(shape + (rank,))
            if row is None:
                row = {"of": kind, "element": element, "gate": list(gate) if gate else None,
                       "percent": ["0"] * len(levels), "text": [None] * len(levels)}
                by_key[shape + (rank,)] = row
                rows.append(row)
            dice = effect.get("dice") or {}
            row["percent"][level_idx] = percent
            template = (effect.get("effect_metadata") or {}).get("description") or {}
            row["text"][level_idx] = {
                lang: render_effect(text, dice.get("min"), dice.get("max"))
                for lang, text in template.items() if text}
    return rows


def _casts_now(effect: Mapping[str, Any]) -> bool:
    return (effect.get("effect_id") in CASTS_A_SPELL_EFFECT_IDS
            and _lands_on_cast(effect.get("triggers")) and not effect.get("delay")
            and not effect.get("random") and not _client_only(effect)
            and _ungated(effect.get("target_mask")))


def _spells_reached(level: Mapping[str, Any], key: str,
                    spell_lookup: Mapping[int, Mapping[str, Any]], seen: frozenset
                    ) -> List[Tuple[Mapping[str, Any], Mapping[str, Any], bool]]:
    """(spell, its level, cast with it) for each spell a level places or casts, then theirs."""
    out: List[Tuple[Mapping[str, Any], Mapping[str, Any], bool]] = []
    for effect in level.get(key) or []:
        effect_id = effect.get("effect_id")
        if effect_id not in PLACED_BY_EFFECT and effect_id not in CASTS_A_SPELL_EFFECT_IDS:
            continue
        dice = effect.get("dice") or {}
        child_id = (BOMB_SPELLS.get(dice.get("min")) if effect_id == BOMB_EFFECT_ID
                    else dice.get("min"))
        child = spell_lookup.get(child_id)
        cast = (child_id, dice.get("max"))
        if child is None or cast in seen:
            continue
        now = _casts_now(effect)
        for child_level in child.get("levels") or []:
            if child_level.get("grade") != dice.get("max"):
                continue
            out.append((child, child_level, now))
            for child_key in ("effects", "critical_effects"):
                out.extend((spell, spell_level, now and deeper and child_key == "effects")
                           for spell, spell_level, deeper in _spells_reached(
                               child_level, child_key, spell_lookup, seen | {cast}))
    return out


def _hp_share_hits_at(level: Mapping[str, Any], key: str, spell_id: Any,
                      shown: bool) -> List[Tuple[Any, ...]]:
    """Sorted share hits of a level's tooltip rows when shown, else of the rows that land."""
    hits = [_hp_share_hit(effect, spell_id) for effect in level.get(key) or []
            if _client_only(effect) == shown]
    return sorted((kind, element, gate or (), percent)
                  for kind, element, gate, percent in filter(None, hits))


def _check_hp_shares_reached(spell: Mapping[str, Any],
                             spell_lookup: Mapping[int, Mapping[str, Any]]) -> None:
    """Raise unless the shares the tooltip rows show are those the spells cast with it deal."""
    spell_id = spell.get("ankama_id")
    for level in spell.get("levels") or []:
        for key in ("effects", "critical_effects"):
            dealt: List[Tuple[Any, ...]] = []
            for child, child_level, now in _spells_reached(
                    level, key, spell_lookup, frozenset(((spell_id, level.get("grade")),))):
                child_id = child.get("ankama_id")
                hits = _hp_share_hits_at(child_level, "effects", child_id, shown=False)
                critical = _hp_share_hits_at(child_level, "critical_effects", child_id,
                                             shown=False)
                if not hits and not critical:
                    continue
                if not now or (child_level.get("critical_hit_probability") and critical != hits):
                    raise RuntimeError("spell %s reaches %s, whose share of HP nothing reads"
                                       % (spell_id, child_id))
                dealt.extend(hits)
            if sorted(dealt) != _hp_share_hits_at(level, key, spell_id, shown=True):
                raise RuntimeError("spell %s shows a share of HP the spells it casts do not deal"
                                   % spell_id)


def hp_share_entry(spell: Mapping[str, Any],
                   spell_lookup: Optional[Mapping[int, Mapping[str, Any]]] = None
                   ) -> Optional[Dict[str, Any]]:
    """The hits of a share of a life total a spell deals to enemies, or None."""
    _check_hp_shares_reached(spell, spell_lookup or {})
    normal = _hp_share_rows(spell, critical=False)
    can_crit = any(level.get("critical_effects") for level in spell.get("levels") or [])
    critical = _hp_share_rows(spell, critical=True) if can_crit else None
    if not normal and not critical:
        return None
    return {"spell_id": spell.get("ankama_id"), "name": pick_name(spell),
            "normal": normal, "critical": critical}


def build_hp_share_map(class_data: Mapping[str, Any],
                       all_spells: Sequence[Mapping[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """{class: [hp_share_entry]} over the class spells, then the shared ones under default."""
    breed_lookup = _build_breed_lookup(class_data)
    spell_lookup = _build_spell_lookup(all_spells)
    out: Dict[str, List[Dict[str, Any]]] = {}
    for spell in sorted(all_spells, key=_sort_key):
        classes = _classes_for_spell(spell, breed_lookup)
        if not classes:
            continue
        entry = hp_share_entry(spell, spell_lookup)
        if entry is None:
            continue
        for class_name in sorted(classes):
            out.setdefault(class_name, []).append(dict(entry))
    for spell in sorted((class_data.get("default") or {}).get("spells") or [], key=_sort_key):
        entry = hp_share_entry(spell, spell_lookup)
        if entry is not None:
            out.setdefault("default", []).append(entry)
    return out


def _dofus2_effect_rows(game_version: str, raw_tag: Optional[str] = None) -> List[Mapping[str, Any]]:
    """Every effect row of the 2.73 spell levels; empty for the other versions."""
    if game_version != "dofus2":
        return []
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import fashionista_version
    tag = raw_tag or fashionista_version.FASHIONISTA_DOFUS2_VERSION
    path = root / "itemscraper" / "raw" / tag / "spell_levels.json"
    if not path.exists():
        raise SystemExit("missing %s: the Dofus 2 client-only rows and zones are read there"
                         % path)
    return [effect for level in load_json(path)
            for key in ("effects", "criticalEffect")
            for effect in level.get(key) or []]


def _client_only_effects(rows: Iterable[Mapping[str, Any]]) -> frozenset:
    """Uids of the 2.73 rows the client marks forClientOnly."""
    return frozenset(effect.get("effectUid") for effect in rows if effect.get("forClientOnly"))


def _raw_zones(rows: Iterable[Mapping[str, Any]]) -> Dict[Any, str]:
    """{uid: rawZone} of the 2.73 rows."""
    return {effect.get("effectUid"): effect.get("rawZone") or "" for effect in rows}


def _bomb_spells(game_version: str, raw_tag: Optional[str] = None) -> Dict[int, int]:
    """{bomb monster id: its explosion spell}, the archive table get_spells reads."""
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import fashionista_version
    tag = raw_tag or {"dofus3": fashionista_version.FASHIONISTA_VERSION,
                      "beta": fashionista_version.FASHIONISTA_BETA_VERSION,
                      "dofus2": fashionista_version.FASHIONISTA_DOFUS2_VERSION}.get(game_version)
    path = root / "itemscraper" / "raw" / str(tag) / "bomb_spells.json"
    if not tag or not path.exists():
        return {}
    return {int(monster_id): int(record.get("explodSpellId") or 0)
            for monster_id, record in _load_datacenter_table(path).items()}


def _sort_key(spell: Mapping[str, Any]) -> tuple:
    return (spell.get("order") or 0, spell.get("ankama_id") or 0)


def _build_breed_lookup(class_data: Mapping[str, Any]) -> Dict[int, str]:
    lookup: Dict[int, str] = {}
    for class_name, payload in class_data.items():
        if class_name == "default" or not isinstance(payload, Mapping):
            continue
        breed_id = payload.get("breed_id")
        if breed_id is None:
            continue
        try:
            lookup[int(breed_id)] = class_name
        except (TypeError, ValueError):
            continue
    return lookup


def _class_books(class_data: Mapping[str, Any]) -> Dict[str, Set[Any]]:
    """{class: the spell ids its class block lists}, the book get_spells read from the breed."""
    books: Dict[str, Set[Any]] = {}
    for class_name, payload in class_data.items():
        if class_name == "default" or not isinstance(payload, Mapping):
            continue
        spells = payload.get("spells")
        if isinstance(spells, list) and spells:
            books[class_name] = {entry.get("ankama_id") for entry in spells
                                 if isinstance(entry, Mapping)}
    return books


def _classes_for_spell(spell: Mapping[str, Any], breed_lookup: Mapping[int, str]) -> Set[str]:
    classes: Set[str] = set()
    variant = spell.get("variant_group")
    if isinstance(variant, Mapping):
        breed_id = variant.get("breed_id")
        try:
            breed_key = int(breed_id)
        except (TypeError, ValueError):
            breed_key = None
        if breed_key is not None:
            class_name = breed_lookup.get(breed_key)
            if class_name:
                classes.add(class_name)

    breed_ids = spell.get("breed_ids") or []
    for breed_id in breed_ids:
        try:
            breed_key = int(breed_id)
        except (TypeError, ValueError):
            continue
        class_name = breed_lookup.get(breed_key)
        if class_name:
            classes.add(class_name)
    return classes


def _extract_default_entries(class_data: Mapping[str, Any], spell_lookup: Mapping[int, Mapping[str, Any]]) -> List[SpellEntry]:
    payload = class_data.get("default")
    if not payload:
        return []
    entries: List[SpellEntry] = []
    for spell in sorted(payload.get("spells", []), key=_sort_key):
        converted = convert_spell(spell, spell_lookup=spell_lookup)
        if converted:
            entries.append(converted)
    return entries


def _merge_spell_lists(
    primary: Optional[Sequence[SpellEntry]],
    extras: Sequence[SpellEntry],
) -> List[SpellEntry]:
    merged: List[SpellEntry] = list(primary or [])
    seen = {entry.name for entry in merged}
    # The class map's default block is the same pick under the client's names
    seen_ids = {entry.ankama_id for entry in merged if entry.ankama_id}
    for entry in extras:
        if entry.name in seen or entry.ankama_id in seen_ids:
            continue
        merged.append(entry)
        seen.add(entry.name)
        if entry.ankama_id:
            seen_ids.add(entry.ankama_id)
    return merged


def _prune_missing_links(spells_by_class: Mapping[str, List[SpellEntry]]) -> None:
    for entries in spells_by_class.values():
        names = {entry.name for entry in entries}
        for entry in entries:
            if entry.is_linked and entry.is_linked[1] not in names:
                entry.is_linked = None


def _select_named_defaults(
    all_spells: Sequence[Mapping[str, Any]],
    spell_lookup: Mapping[int, Mapping[str, Any]],
) -> List[SpellEntry]:
    entries: List[SpellEntry] = []
    missing: List[str] = []
    fell_back: List[str] = []
    # The same pick as the reference, so both files carry the same ids
    for spec, spell in select_default_spells(all_spells):
        if spell:
            converted = convert_spell(spell, spell_lookup=spell_lookup)
            if converted:
                converted = replace(converted, name=spec.name)
                if spec.grades_are_charges:
                    converted = _charged_grade_only(converted)
                if spec.item_effect is not None:
                    converted = _as_the_item_says(converted, spec.item_effect)
                if spec.level_requirement:
                    # Level of the item that grants the spell, not the spell's own
                    converted = replace(
                        converted,
                        level_requirements=[spec.level_requirement]
                        * len(converted.level_requirements),
                    )
                entries.append(converted)
                continue
        legacy = LEGACY_DEFAULT_SPELLS.get(spec.name)
        if legacy:
            if spec.name == "Weapon Skill" and WEAPON_SKILL_READ_FROM_THE_CLIENT:
                legacy = _weapon_power_grades(legacy, spell)
            if not spec.hand_written:
                fell_back.append(spec.name)
            # The client's own id, so the page finds the spell's description
            ankama_id = spec.ankama_id or int((spell or {}).get("ankama_id") or 0)
            entries.append(replace(deepcopy(legacy),
                                   ankama_id=ankama_id or legacy.ankama_id))
            continue
        missing.append(spec.name)
    if fell_back:
        print(
            "Warning: hand-written values used for these default spells, the "
            "client no longer lists them under that name or id: "
            + ", ".join(fell_back),
            file=sys.stderr,
        )
    if missing:
        print(
            "Warning: the following default spells were not found in transformed_spells.json: "
            + ", ".join(missing),
            file=sys.stderr,
        )
    return entries


def _weapon_power_grades(entry: SpellEntry, spell: Optional[Mapping[str, Any]]) -> SpellEntry:
    """The stand-in with the weapon Power each of the client's grades gives."""
    levels = (spell or {}).get("levels") or []

    def power(level: Mapping[str, Any], key: str) -> str:
        amounts = [str(effect["dice"]["min"]) for effect in level.get(key) or []
                   if (effect.get("effect_metadata") or {}).get("characteristic")
                   == WEAPON_POWER_CHARACTERISTIC]
        if len(amounts) != 1:
            raise SystemExit("%s: %d weapon Power rows in a grade, expected one. "
                             "Read the spell again." % (entry.name, len(amounts)))
        return amounts[0]

    if not levels:
        raise SystemExit("%s: the client has no grade for it." % entry.name)
    return replace(
        entry,
        level_requirements=[int(level["min_player_level"]) for level in levels],
        non_crit_ranges=[[power(level, "effects") for level in levels]],
        crit_ranges=[[power(level, "critical_effects") for level in levels]],
    )


def _as_the_item_says(entry: SpellEntry, effect) -> SpellEntry:
    """Apply what the item card says over the hidden spell's shape."""
    rows = [index for index, element in enumerate(entry.elements)
            if not str(element).startswith("buff")]
    changes: Dict[str, Any] = {}
    if effect.element_alternatives and len(rows) > 1:
        # One row per group, which _element_alternatives reads as only one landing
        changes["aggregates"] = [
            (ATTACK_ELEMENT_LABEL if position == 0 else "", [index])
            for position, index in enumerate(rows)]
    if effect.stacks:
        changes["stacks"] = effect.stacks
    if effect.conditional_trigger:
        conditional = dict(entry.conditional or {})
        for index in rows:
            conditional[index] = effect.conditional_trigger
        changes["conditional"] = conditional
    if not effect.cast_by_the_player:
        changes["casting"] = None
    return replace(entry, **changes) if changes else entry


def _charged_grade_only(entry: SpellEntry) -> SpellEntry:
    """Keep only the last grade when grades are charge states."""
    grades = len(entry.level_requirements)
    if grades < 2:
        return entry
    for rows in (entry.non_crit_ranges, entry.crit_ranges):
        for row in rows or []:
            dernier = _parse_damage_literal(str(row[-1]))
            if dernier == (0, 0) and any(
                    _parse_damage_literal(str(value)) != (0, 0) for value in row):
                raise SystemExit(
                    "%s: the last grade is not the fullest, so keeping it "
                    "would drop damage. Read the spell again."
                    % entry.name)
    return replace(
        entry,
        level_requirements=entry.level_requirements[-1:],
        non_crit_ranges=[[row[-1]] for row in entry.non_crit_ranges],
        crit_ranges=([[row[-1]] for row in entry.crit_ranges]
                     if entry.crit_ranges is not None else None),
        casting=({cle: valeurs[-1:] for cle, valeurs in entry.casting.items()}
                 if entry.casting else entry.casting),
    )


def _first_grade_when_one_level_opens_them(entry: SpellEntry) -> SpellEntry:
    """Keep the first grade when every grade opens at one level: the caster's level does not pick it."""
    if len(entry.level_requirements) < 2 or len(set(entry.level_requirements)) != 1:
        return entry
    return replace(
        entry,
        level_requirements=entry.level_requirements[:1],
        non_crit_ranges=[row[:1] for row in entry.non_crit_ranges],
        crit_ranges=([row[:1] for row in entry.crit_ranges]
                     if entry.crit_ranges is not None else None),
        casting=({key: values[:1] for key, values in entry.casting.items()}
                 if entry.casting else entry.casting),
        counter=_first_grade_of_the_counter(entry.counter),
    )


def _first_grade_of_the_counter(counter: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not counter:
        return counter
    out = dict(counter)
    if "moves" in out:
        out["moves"] = out["moves"][:1]
    if "buffs" in out:
        out["buffs"] = [(gates, token, normal[:1], critical[:1] if critical else critical)
                        for gates, token, normal, critical in out["buffs"]]
    return out


def _not_a_self_buff(spell: Mapping[str, Any]) -> bool:
    """True when this spell's characteristic rows are not the caster's."""
    try:
        ankama_id = int(spell.get("ankama_id"))
    except (TypeError, ValueError):
        return False
    quote = NOT_A_SELF_BUFF.get(ankama_id)
    if quote is None:
        return False
    text = str(spell.get("description_fr") or "")
    if quote.lower() not in text.lower():
        raise SystemExit(
            "spell %s no longer says %r; its buff rows were dropped on that "
            "sentence and the exclusion has to be decided again"
            % (ankama_id, quote))
    return True


# Ebony Dofus: a melee attack raises the ranged damage and a ranged one the melee damage, its card shows its poison
BOOSTS_THE_OTHER_REACH = frozenset((18645,))
_MISSING = object()


def _stat_buff_gates(effect: Mapping[str, Any]) -> Tuple[Tuple[str, str, str], ...]:
    """The caster counter gates an effect's mask puts on it."""
    return tuple(CASTER_COUNTER_BRANCH.findall(str(effect.get("target_mask") or "")))


AURA_MASK_TOKEN = re.compile(r"^\*?(HCH|ICH|hch)\{?([\d,]+)\}?$")


def _aura_tokens(effect: Mapping[str, Any]) -> List[Tuple[str, Set[int]]]:
    tokens = []
    for part in str(effect.get("target_mask") or "").split(","):
        match = AURA_MASK_TOKEN.match(part.strip())
        if match:
            tokens.append((match.group(1), {int(aura) for aura in match.group(2).split(",") if aura}))
    return tokens


def _auras_named(spell: Mapping[str, Any]) -> Set[int]:
    named: Set[int] = set()
    for level in spell.get("levels") or []:
        for key in ("effects", "critical_effects"):
            for effect in level.get(key, []):
                for _kind, auras in _aura_tokens(effect):
                    named |= auras
    return named


def _one_aura_of_several(effect: Mapping[str, Any], named: Set[int]) -> bool:
    """True when the row needs an aura the spell trades for others (Ovation: Power on the Crimson Bellaura only)."""
    return any(kind == "HCH" and auras < named for kind, auras in _aura_tokens(effect))


def _stat_buff_rows_by_gate(spell: Mapping[str, Any], level_count: int
                            ) -> Dict[Tuple[str, Tuple[Tuple[str, str, str], ...]], Dict[str, Any]]:
    """{(token, counter gates): row}, one row per stat and gate so a gated effect keeps its own value."""
    rows: Dict[Tuple[str, Tuple[Tuple[str, str, str], ...]], Dict[str, Any]] = {}
    rolled = set()
    named = _auras_named(spell)
    for key in ("effects", "critical_effects"):
        for level_idx, level in enumerate(spell.get("levels") or []):
            for effect in level.get(key, []):
                token = _stat_buff_token(effect, level)
                if not token:
                    continue
                if _one_aura_of_several(effect, named):
                    continue
                value = _format_buff_value(effect.get("dice"))
                if not value:
                    continue
                # A range is rolled at each cast (Ecaflip)
                if token in CASTER_BUFF_TOKENS and "-" in value:
                    rolled.add(token)
                row = rows.setdefault((token, _stat_buff_gates(effect)), {
                    "token": token,
                    "normal": [None] * level_count,
                    "critical": None,
                    "order": effect.get("order") or 0,
                    "group": _MISSING,
                    "waits": set(),
                    "on_cast": set(),
                })
                waits = None
                if BUFFS_WAIT_FOR_THEIR_TRIGGER:
                    waits = (INITIAL_ALLY if _lands_on_an_ally_an_earlier_cast_marked(
                                 effect, level.get(key) or [])
                             else _what_a_buff_waits_for(effect))
                    row["waits"].add(waits)
                group = effect.get("group") if effect.get("random") else None
                row["group"] = group if row["group"] in (_MISSING, group) else None
                if THE_CAST_VALUE_STAYS:
                    if waits is not None and (key, level_idx) in row["on_cast"]:
                        continue
                    if waits is None:
                        row["on_cast"].add((key, level_idx))
                if key == "effects":
                    row["normal"][level_idx] = value
                    continue
                if row["critical"] is None:
                    row["critical"] = [None] * level_count
                row["critical"][level_idx] = value
    return {gate: row for gate, row in rows.items() if gate[0] not in rolled}


def _holds_at_the_start(spell: Mapping[str, Any], gates: Sequence[Tuple[str, str, str]],
                        spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]) -> bool:
    """True when every counter gate holds at the value the counter starts a fight with."""
    starts = _counter_starts(spell_lookup, {gate[0] for gate in gates})
    unread = sorted({gate[0] for gate in gates} - set(starts))
    if unread:
        raise SystemExit(
            "spell %s gates a buff on counter %s, whose start value the counter spell "
            "does not give; the buff row cannot be chosen"
            % (spell.get("ankama_id"), ", ".join(unread)))
    return all(_gate_holds(gate, starts[gate[0]]) for gate in gates)


def _buffs_from_the_summon(spell: Mapping[str, Any], level_count: int,
                           spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                           ) -> Dict[Any, Dict[str, Any]]:
    """The rows of the listed spell the summon runs on its summoner as it appears."""
    child_id, quote = BUFFS_FROM_THE_SUMMON.get(spell.get("ankama_id")) or (None, None)
    if child_id is None or not _checked_quote(spell, {spell.get("ankama_id"): quote}):
        return {}
    child = (spell_lookup or {}).get(child_id)
    rows = _stat_buff_rows_by_gate({**child, "levels": child["levels"][:level_count]}
                                   if child else {}, level_count)
    if not rows:
        raise SystemExit("spell %s: %s gives its caster no buff any more"
                         % (spell.get("ankama_id"), child_id))
    return rows


def _child_level(effect: Mapping[str, Any], spell_lookup: Mapping[int, Mapping[str, Any]]
                 ) -> Optional[Mapping[str, Any]]:
    """The level of the spell an effect runs or places, at its grade."""
    dice = effect.get("dice") or {}
    return next((level for level in (spell_lookup.get(dice.get("min")) or {}).get("levels") or []
                 if level.get("grade") == dice.get("max")), None)


def _buffs_run_at_once(effects: Sequence[Mapping[str, Any]], spell_lookup: Mapping[int, Mapping[str, Any]],
                       in_an_aura: bool, depth: int = 3) -> List[Mapping[str, Any]]:
    """The buffs no state or event gates in the spells these effects run on the caster, or place in an aura."""
    found: List[Mapping[str, Any]] = []
    for effect in effects:
        if (_client_only(effect) or effect.get("delay") or effect.get("random")
                or not _lands_on_cast(effect.get("triggers"))):
            continue
        child = (_child_level(effect, spell_lookup) or {}).get("effects") or []
        if effect.get("effect_id") == PLACES_AN_AURA_EFFECT_ID and in_an_aura:
            side = "a"
        elif effect.get("effect_id") in CASTS_A_SPELL_EFFECT_IDS and effect.get("target_mask") == "C" and not in_an_aura:
            side = "C"
            if depth:
                found += _buffs_run_at_once(child, spell_lookup, in_an_aura, depth - 1)
        else:
            continue
        found += [buff for buff in child
                  if _stat_buff_token(buff) and not _client_only(buff) and not buff.get("delay")
                  and _ungated(buff.get("target_mask")) and side in _mask_tokens(buff)
                  and _lands_on_cast(buff.get("triggers"))]
    return found


def _buffs_of_the_spells_run(spell: Mapping[str, Any], level_count: int,
                             spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                             ) -> Dict[Any, Dict[str, Any]]:
    """The buff rows of the spells a cast runs on its caster, then those an aura it places gives its side."""
    rows: Dict[Any, Dict[str, Any]] = {}
    if not BUFFS_OF_THE_SPELLS_RUN or not spell_lookup:
        return rows
    for in_an_aura in (False, True):
        levels = [{"effects": _buffs_run_at_once(level.get("effects") or [], spell_lookup, in_an_aura)}
                  for level in (spell.get("levels") or [])[:level_count]]
        for gate, row in _stat_buff_rows_by_gate({"levels": levels}, level_count).items():
            if in_an_aura:
                row["waits"] = {IN_THE_AURA}
            rows.setdefault(gate, row)
    return rows


def _extract_stat_buff_rows(spell: Mapping[str, Any], level_count: int,
                            spell_lookup: Optional[Mapping[int, Mapping[str, Any]]] = None
                            ) -> List[Dict[str, Any]]:
    if _not_a_self_buff(spell) or spell.get("ankama_id") in BOOSTS_THE_OTHER_REACH:
        return []
    levels = spell.get("levels") or []
    if not levels or level_count <= 0:
        return []
    rows = _stat_buff_rows_by_gate(spell, level_count)
    for found in (_buffs_from_the_summon(spell, level_count, spell_lookup),
                  _buffs_of_the_spells_run(spell, level_count, spell_lookup)):
        for gate, row in found.items():
            rows.setdefault(gate, row)

    supplemental: List[Dict[str, Any]] = []
    for (token, gates), row in rows.items():
        if gates and not _holds_at_the_start(spell, gates, spell_lookup):
            continue
        filled_normal = _fill_missing_row(row["normal"])
        filled_crit = _fill_missing_row(row["critical"]) if row["critical"] else None
        supplemental.append(
            {
                "token": token,
                "element": repr(token),
                "normal": filled_normal,
                "critical": filled_crit,
                "order": row["order"],
                "group": None if row["group"] is _MISSING else row["group"],
                "waits": _what_a_buff_row_waits_for(row["waits"]),
                "gates": gates,
            }
        )

    supplemental.sort(key=lambda item: (BUFF_SORT_ORDER.get(item["token"], 1000), item["order"], item["element"]))
    return supplemental


def _gated_buff_rows_off_at_the_start(spell: Mapping[str, Any], level_count: int,
                                      spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                                      ) -> List[Dict[str, Any]]:
    """The counter-gated buff rows _extract_stat_buff_rows leaves out, the start value failing them."""
    if _not_a_self_buff(spell) or not spell.get("levels") or level_count <= 0:
        return []
    out = []
    for (token, gates), row in _stat_buff_rows_by_gate(spell, level_count).items():
        if not gates or _holds_at_the_start(spell, gates, spell_lookup):
            continue
        out.append({"token": token, "gates": gates, "order": row["order"],
                    "normal": _fill_missing_row(row["normal"]),
                    "critical": _fill_missing_row(row["critical"]) if row["critical"] else None})
    out.sort(key=lambda item: (BUFF_SORT_ORDER.get(item["token"], 1000), item["order"], item["gates"]))
    return out


def _lands_on_an_ally_an_earlier_cast_marked(effect: Mapping[str, Any],
                                             effects: Sequence[Mapping[str, Any]]) -> bool:
    """True when the row needs a state that only a later row of the same cast puts on the same allies (Loving Arrows)."""
    tokens = [token for token in str(effect.get("target_mask") or "").split(",") if token]
    required, forbidden = _gate_states(effect.get("target_mask"))
    letters = {token for token in tokens if len(token) == 1 and token.isalpha()}
    if (len(required) != 1 or forbidden or not letters or len(tokens) != len(letters) + 1
            or letters & CASTER_OR_ENEMY_MASK_LETTERS):
        return False
    state = next(iter(required))
    position = next(index for index, other in enumerate(effects) if other is effect)
    setters = [index for index, other in enumerate(effects)
               if other.get("effect_id") == APPLIES_STATE_EFFECT_ID and other.get("value") == state]
    return (bool(setters) and min(setters) > position
            and all(_lands_on_cast(effects[index].get("triggers")) and not effects[index].get("delay")
                    and set(str(effects[index].get("target_mask") or "").split(",")) == letters
                    for index in setters)
            and not any(other.get("effect_id") in CASTS_A_SPELL_EFFECT_IDS
                        and _lands_on_cast(other.get("triggers"))
                        for other in effects[:position]))


def _what_a_buff_waits_for(effect: Mapping[str, Any]) -> Optional[str]:
    """None when the effect lands on the cast, else its token, "" for a trigger no token reads."""
    triggers = effect.get("triggers")
    if not _lands_on_cast(triggers):
        codes = frozenset(code for code in str(triggers).split("|") if code)
        delayed = DELAYED_TRIGGERS.get(next(iter(codes))) if len(codes) == 1 else None
        return delayed or BUFF_TRIGGERS.get(codes, "")
    return LATER_TURN if effect.get("delay") else None


def _what_a_buff_row_waits_for(waits: Set[Optional[str]]) -> Optional[str]:
    """None when a buff row lands on the cast, else its token, "" when no one token reads it."""
    if not waits or None in waits:
        return None
    return next(iter(waits)) if len(waits) == 1 else ""


def _on_the_casters_summons_only(effect: Mapping[str, Any]) -> bool:
    letters = {token for token in str(effect.get("target_mask") or "").split(",") if len(token) == 1}
    return "P" in letters and letters <= OWN_SUMMONS_ONLY_MASK_LETTERS


def _stat_buff_token(effect: Mapping[str, Any], level: Optional[Mapping[str, Any]] = None) -> Optional[str]:
    if _on_the_casters_summons_only(effect):
        return None
    metadata = effect.get("effect_metadata") or {}
    characteristic = metadata.get("characteristic")
    token = STAT_BUFF_CHARACTERISTICS.get(characteristic)
    if not token:
        token = CASTER_BUFF_CHARACTERISTICS.get(characteristic)
        if not token or not (_lands_on_the_caster(effect) or _lands_on_a_caster_who_targets_themselves(effect, level)):
            return None

    description = (metadata.get("description") or {}).get("en", "").lower()

    # Sign is in the label, per client: "-#1% ..." (dofus3, beta), "Reduces ..." (dofus2)
    label = description.strip()
    if label.startswith("-") or label.startswith("reduces"):
        return None

    if token in ALWAYS_BUFF_TOKENS:
        return token
    if "steals" in description:
        return token

    bonus_type = metadata.get("bonus_type")
    try:
        bonus_value = int(bonus_type)
    except (TypeError, ValueError):
        bonus_value = None
    if bonus_value and bonus_value > 0:
        return token
    return None


def _lands_on_the_caster(effect: Mapping[str, Any]) -> bool:
    return "C" in str(effect.get("target_mask") or "").split(",") and not _client_only(effect)


def _lands_on_a_caster_who_targets_themselves(effect: Mapping[str, Any], level: Optional[Mapping[str, Any]]) -> bool:
    """True when the row lands on any fighter targeted and the level can target its caster (Dofus 2 Piercing Shots)."""
    return (((level or {}).get("range") or {}).get("min") == 0 and set(_mask_tokens(effect)) == {"a", "A"}
            and not effect.get("random") and not _client_only(effect))


def _format_buff_value(dice: Optional[Mapping[str, Any]]) -> Optional[str]:
    if not dice:
        return None
    min_val = dice.get("min")
    max_val = dice.get("max")
    if min_val is None:
        return None
    if max_val in (None, 0, min_val):
        return str(min_val)
    return f"{min_val}-{max_val}"


def _fill_missing_row(values: Optional[Sequence[Optional[str]]]) -> List[str]:
    if not values:
        return []
    filled: List[str] = []
    last_value: Optional[str] = None
    for value in values:
        if value is None:
            filled.append(last_value or "0")
        else:
            filled.append(value)
            last_value = value
    return filled


_STACK_CAP_IN_TEXT = {
    "fr": re.compile(r"cumulable\s+(\d+)\s+fois", re.IGNORECASE),
    "en": re.compile(r"stackable\s+(\d+)\s+times?", re.IGNORECASE),
}


def _stack_limit_from_description(spell: Mapping[str, Any]) -> Optional[int]:
    """Stack cap from the fr and en text, when both agree (Eliotrope portals)."""
    caps = set()
    for lang, pattern in _STACK_CAP_IN_TEXT.items():
        text = spell.get("description_%s" % lang) or ""
        # "[!]" marks a text left in French
        if lang != "fr" and text.startswith("[!]"):
            continue
        match = pattern.search(text)
        if not match:
            return None
        caps.add(int(match.group(1)))
    if len(caps) != 1:
        return None
    cap = caps.pop()
    return cap if cap > 1 else None


def _declared_stack_limit(spell: Mapping[str, Any]) -> Tuple[Optional[int], bool]:
    stack_values: List[int] = []
    declared = False
    for level in spell.get("levels") or []:
        try:
            stack = int(level.get("max_stack"))
        except (TypeError, ValueError):
            continue
        if stack < 1:
            continue
        declared = True
        if stack > 1:
            stack_values.append(stack)
    return (max(stack_values) if stack_values else None), declared


def _ends_before_the_next_cast(spell: Mapping[str, Any]) -> bool:
    """True when the spell's cooldown outlasts every boost it counts, so its stack cap is one of another row (Sentinel's loss per MP used)."""
    levels = spell.get("levels") or []
    counted = [(level, effect) for level in levels for effect in level.get("effects") or []
               if _stat_buff_token(effect) and _lands_on_cast(effect.get("triggers"))]
    return bool(counted) and all(0 < (effect.get("duration") or 0) < (level.get("min_cast_interval") or 0)
                                 for level, effect in counted)


def _extract_stack_limit(spell: Mapping[str, Any]) -> Optional[int]:
    limit, declared = _declared_stack_limit(spell)
    if limit and _ends_before_the_next_cast(spell):
        return None
    if limit:
        return limit
    # Description only when no rank declares max_stack
    if declared:
        return None
    return _stack_limit_from_description(spell)


def _stack_limit_of_a_buff_cast_on_each_hit(spell: Mapping[str, Any],
                                            spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                                            ) -> Optional[int]:
    """The stack cap of the grade a row casts on each fighter it hits, when it stacks a buff the spell counts."""
    caps: List[int] = []
    for level in spell.get("levels") or []:
        counted = {(_stat_buff_token(effect), _format_buff_value(effect.get("dice")))
                   for effect in level.get("effects") or []}
        for effect in level.get("effects") or []:
            if not _casts_now(effect) or not set(_mask_tokens(effect)) - {"C"}:
                continue
            dice = effect.get("dice") or {}
            child = (spell_lookup or {}).get(dice.get("min")) or {}
            for child_level in child.get("levels") or []:
                cap = child_level.get("max_stack")
                if (child_level.get("grade") != dice.get("max") or not isinstance(cap, int)
                        or cap <= 1):
                    continue
                buffs = {(_stat_buff_token(row), _format_buff_value(row.get("dice")))
                         for row in child_level.get("effects") or []
                         if _stat_buff_token(row) and "C" in _mask_tokens(row)}
                if buffs and buffs <= counted:
                    caps.append(cap)
    return max(caps) if caps else None


def _fit_ranges(source: List[Optional[str]], target_len: int) -> List[str]:
    if target_len <= 0:
        return []
    result: List[str] = []
    last_value: Optional[str] = None
    for idx in range(target_len):
        value = source[idx] if idx < len(source) else None
        if value:
            last_value = value
            result.append(value)
        else:
            result.append(last_value or "0-0")
    return result


def _extract_best_element_groups(rows: Sequence[Mapping[str, Any]]) -> Dict[Any, List[int]]:
    groups: Dict[Any, List[int]] = {}
    for idx, row in enumerate(rows):
        group = row.get("best_element_group")
        if group is None:
            continue
        groups.setdefault(group, []).append(idx)
    return {key: sorted(indexes) for key, indexes in groups.items()}


def _build_state_aggregates(
    rows: Sequence[Mapping[str, Any]],
    total_row_count: int,
) -> Optional[List[Tuple[str, List[int]]]]:
    """Rows under different mask states are alternatives (Schnaps sober or drunk)."""
    groups: Dict[Any, List[int]] = {}
    for idx, row in enumerate(rows):
        state = row.get("state_group")
        if state is None:
            return None
        groups.setdefault(state, []).append(idx)
    if len(groups) < 2:
        return None
    aggregates = [("", sorted(indexes)) for _state, indexes in
                  sorted(groups.items(), key=lambda pair: min(pair[1]))]
    for idx in range(len(rows), total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


STATE_IN_MASK = re.compile(r"\*?([eE])(\d+)")


def _state_token(state_group: Optional[str]) -> str:
    """State ids the mask names, "!" in front of one that must be absent."""
    if not state_group:
        return ""
    parts: List[str] = []
    for sign, state_id in STATE_IN_MASK.findall(state_group):
        parts.append(state_id if sign == "E" else "!%s" % state_id)
    if not parts:
        return ""
    return "State %s" % ",".join(parts)


def _label_state_aggregates(
    rows: Sequence[Mapping[str, Any]],
    aggregates: Sequence[Tuple[str, Sequence[int]]],
) -> List[Tuple[str, List[int]]]:
    """Name each alternative after the state that gates it."""
    labelled: List[Tuple[str, List[int]]] = []
    for label, indexes in aggregates:
        if not label and indexes and indexes[0] < len(rows):
            label = _state_token(rows[indexes[0]].get("state_group"))
        labelled.append((label, list(indexes)))
    return labelled


def _collapse_identical_aggregates(
    aggregates: Optional[Sequence[Tuple[str, Sequence[int]]]],
    elements: Sequence[str],
    non_crit: Sequence[Sequence[str]],
) -> Optional[List[Tuple[str, List[int]]]]:
    """Collapse groups printing the same line; labelled groups never collapse."""
    if not aggregates or len(aggregates) < 2:
        return aggregates

    def shape(indexes):
        return tuple((elements[idx], tuple(non_crit[idx])) for idx in indexes
                     if idx < len(non_crit))

    first = shape(aggregates[0][1])
    if not first:
        return aggregates
    run = 0
    for label, indexes in aggregates:
        if label or shape(indexes) != first:
            break
        run += 1
    if run < 2:
        return aggregates
    return [(label, list(indexes)) for label, indexes in
            [aggregates[0]] + list(aggregates[run:])]


DUPLICATED_ROWS_PATH = Path("itemscraper/duplicated_damage_rows.json")
_duplicated_rows: Optional[Dict[str, Any]] = None


def _duplicated_row_spells() -> Dict[str, Any]:
    global _duplicated_rows
    if _duplicated_rows is None:
        try:
            _duplicated_rows = json.loads(
                DUPLICATED_ROWS_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _duplicated_rows = {}
    return _duplicated_rows


def _build_duplicated_row_aggregates(
    ankama_id: Any,
    rows: Sequence[Mapping[str, Any]],
    total_row_count: int,
) -> Optional[List[Tuple[str, List[int]]]]:
    """Spells whose rows are copies, listed by find_duplicated_damage_rows.py."""
    entry = _duplicated_row_spells().get(str(ankama_id))
    if not entry:
        return None
    kept = int(entry.get("kept") or 0)
    if not kept or len(rows) != 2 * kept:
        return None

    def copied(row):
        return (row.get("element"), tuple(row.get("ranges") or ()),
                str(row.get("situation") or "").partition("|")[0])

    # The list is keyed by spell id, not by version
    if [copied(row) for row in rows[:kept]] != [copied(row) for row in rows[kept:]]:
        return None
    aggregates = [("", list(range(kept))), ("", list(range(kept, len(rows))))]
    for idx in range(len(rows), total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


CASTER_COUNTER_BRANCH = re.compile(r"\*Ct(\d+)([=<>])(\d+)")
COUNTER_INIT_EFFECT_ID = 4070
COUNTER_LABEL = "Counter %s%s%s"
# "Increases / Decreases the #1 counter by #3", the counter in dice min, the step in value
COUNTER_STEP_EFFECT_IDS = {4071: 1, 4072: -1}
# "#1: -#3 AP" and "#1: +#3 AP", the spell in dice min, the AP in value
AP_COST_STEP_EFFECT_IDS = {285: -1, RAISES_ITS_AP_COST_EFFECT_ID: 1}
# Rows running a child spell, the spell in dice min at the grade in dice max
RUNS_A_CHILD_EFFECT_IDS = CASTS_A_SPELL_EFFECT_IDS | {2160}
CHILD_DEPTH = 3


def _counter_starts(spell_lookup: Optional[Mapping[int, Mapping[str, Any]]],
                    counter_ids: Iterable[str]) -> Dict[str, int]:
    """{counter id: the value its first grade sets it to}, read from the counter spell."""
    starts: Dict[str, int] = {}
    for counter in counter_ids:
        levels = ((spell_lookup or {}).get(int(counter)) or {}).get("levels") or []
        for effect in (levels[0].get("effects") or []) if levels else []:
            if effect.get("effect_id") == COUNTER_INIT_EFFECT_ID:
                starts[counter] = int((effect.get("dice") or {}).get("min") or 0)
                break
    return starts


def _previewed_counter_gate(spell: Mapping[str, Any], row: Mapping[str, Any],
                            spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                            ) -> Optional[Tuple[str, str, str]]:
    """The counter gate a preview row stands for, read on the child spell the cast runs."""
    found: Set[Tuple[str, str, str]] = set()
    for grade_index, level in enumerate(spell.get("levels") or []):
        ranges = row.get("ranges") or []
        if grade_index >= len(ranges):
            return None
        wanted = _parse_damage_literal(str(ranges[grade_index]))
        tokens: Set[Tuple[str, str, str]] = set()
        for effect in level.get("effects") or []:
            dice = effect.get("dice") or {}
            child = (spell_lookup or {}).get(dice.get("min") or 0)
            if not child or child is spell:
                continue
            for child_level in child.get("levels") or []:
                if child_level.get("grade") != dice.get("max"):
                    continue
                for child_effect in child_level.get("effects") or []:
                    child_dice = child_effect.get("dice") or {}
                    low = child_dice.get("min") or 0
                    if (low, child_dice.get("max") or low) != wanted:
                        continue
                    tokens.update(CASTER_COUNTER_BRANCH.findall(
                        str(child_effect.get("target_mask") or "")))
        if len(tokens) != 1:
            return None
        found |= tokens
    return next(iter(found)) if len(found) == 1 else None


def _row_counter_gates(spell: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
                       spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                       ) -> List[Optional[Tuple[str, str, str]]]:
    """The caster counter each row is gated on, from its own mask or the child spell its preview stands for."""
    gates: List[Optional[Tuple[str, str, str]]] = []
    for row in rows:
        own = CASTER_COUNTER_BRANCH.findall(str(row.get("situation") or ""))
        if len(own) == 1:
            gates.append(own[0])
        elif not own and "F50000" in str(row.get("situation") or ""):
            gates.append(_previewed_counter_gate(spell, row, spell_lookup))
        else:
            gates.append(None)
    return gates


def _gate_holds(gate: Tuple[str, str, str], value: int) -> bool:
    _counter, sign, wanted = gate
    return {"=": value == int(wanted), ">": value > int(wanted),
            "<": value < int(wanted)}[sign]


def _label_counter_groups(
    aggregates: Optional[List[Tuple[str, List[int]]]],
    gates: Sequence[Optional[Tuple[str, str, str]]],
    spell_lookup: Optional[Mapping[int, Mapping[str, Any]]],
    read_at: Optional[Mapping[str, int]] = None,
) -> Optional[List[Tuple[str, List[int]]]]:
    """Name each alternative group after its counter gate, the one the counter starts in first
    (or holds at the value `read_at` gives it)."""
    if not aggregates or not any(gates):
        return aggregates
    base = len(gates)
    units: List[List[Tuple[str, List[int]]]] = []
    headed = any(label for label, _indices in aggregates)
    for label, indices in aggregates:
        joins = (units and headed and not label
                 and all(index < base for index in indices)
                 and all(index < base for _label, group in units[-1] for index in group))
        if joins:
            units[-1].append((label, indices))
        else:
            units.append([(label, indices)])
    gated, rest = [], []
    for unit in units:
        indices = [index for _label, group in unit for index in group]
        if all(index >= base for index in indices):
            rest.append((unit, None))
            continue
        unit_gates = {gates[index] if index < base else None for index in indices}
        if len(unit_gates) != 1 or None in unit_gates:
            return aggregates
        gated.append((unit, next(iter(unit_gates))))
    if len(gated) < 2 or len({gate for _unit, gate in gated}) != len(gated):
        return aggregates
    starts = _counter_starts(spell_lookup, {gate[0] for _unit, gate in gated})
    starts.update(read_at or {})
    labelled = []
    for unit, gate in gated:
        head_label, head_indices = unit[0]
        name = COUNTER_LABEL % gate
        unit = [(name if not head_label else "%s - %s" % (name, head_label), head_indices)] + unit[1:]
        start = starts.get(gate[0])
        labelled.append((0 if start is not None and _gate_holds(gate, start) else 1, unit))
    labelled.sort(key=lambda pair: pair[0])
    out: List[Tuple[str, List[int]]] = []
    for _rank, unit in labelled:
        out.extend(unit)
    for unit, _gate in rest:
        out.extend(unit)
    return out


def _counter_from_the_card(spell: Mapping[str, Any],
                           gates: Sequence[Optional[Tuple[str, str, str]]]) -> Dict[str, int]:
    """{counter id: the value the card says the turn's target lands on}, checked on the card and the rows."""
    ankama_id = spell.get("ankama_id")
    if ankama_id not in COUNTER_FROM_THE_CARD:
        return {}
    counter, value, quote = COUNTER_FROM_THE_CARD[ankama_id]
    if quote.lower() not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; its rows were scored at %s on counter %s "
                         "on that sentence" % (ankama_id, quote, value, counter))
    held = {gate for gate in gates if gate and gate[0] == counter and _gate_holds(gate, value)}
    if len(held) != 1:
        raise SystemExit("spell %s: its rows no longer hold one gate on counter %s at %s"
                         % (ankama_id, counter, value))
    return {counter: value}


def _is_a_counter(spell_lookup: Optional[Mapping[int, Mapping[str, Any]]], spell_id: Any) -> bool:
    levels = ((spell_lookup or {}).get(spell_id) or {}).get("levels") or []
    return bool(levels) and any(effect.get("effect_id") == COUNTER_INIT_EFFECT_ID
                                for effect in levels[0].get("effects") or [])


def _grade(spell: Optional[Mapping[str, Any]], grade: Any) -> Optional[Mapping[str, Any]]:
    for level in (spell or {}).get("levels") or []:
        if level.get("grade") == grade:
            return level
    return None


def _step_of(effect: Mapping[str, Any], spell_lookup, gates) -> Optional[Tuple[str, int, Tuple[Tuple[str, str, str], ...]]]:
    """(counter, step, gates) of a row raising or lowering a counter on the cast, else None."""
    counter = (effect.get("dice") or {}).get("min")
    if (effect.get("effect_id") not in COUNTER_STEP_EFFECT_IDS or effect.get("triggers") != "I"
            or not _is_a_counter(spell_lookup, counter)):
        return None
    gates = tuple(gates) + tuple(CASTER_COUNTER_BRANCH.findall(str(effect.get("target_mask") or "")))
    return (str(counter), COUNTER_STEP_EFFECT_IDS[effect["effect_id"]] * int(effect.get("value") or 0),
            gates)


def _counter_steps(spell_id: Any, level: Optional[Mapping[str, Any]], spell_lookup, gates=(), depth=0
                   ) -> List[Tuple[str, int, Tuple[Tuple[str, str, str], ...]]]:
    """[(counter, step, gates)] a cast of this level makes, in order, with the gates each needs."""
    out: List[Tuple[str, int, Tuple[Tuple[str, str, str], ...]]] = []
    for effect in (level or {}).get("effects") or []:
        if effect.get("triggers") != "I" or _client_only(effect):
            continue
        step = _step_of(effect, spell_lookup, gates)
        if step:
            out.append(step)
            continue
        dice = effect.get("dice") or {}
        if (effect.get("effect_id") not in RUNS_A_CHILD_EFFECT_IDS or depth >= CHILD_DEPTH
                or dice.get("min") == spell_id):
            continue
        held = tuple(gates) + tuple(CASTER_COUNTER_BRANCH.findall(str(effect.get("target_mask") or "")))
        child = _grade((spell_lookup or {}).get(dice.get("min")), dice.get("max"))
        if _is_a_counter(spell_lookup, dice.get("min")):
            out.extend(step for step in (_step_of(row, spell_lookup, held)
                                         for row in (child or {}).get("effects") or [])
                       if step and step[0] == str(dice.get("min")))
        else:
            out.extend(_counter_steps(dice.get("min"), child, spell_lookup, held, depth + 1))
    return out


_AP_STEPS_CACHE: Dict[int, Dict[Any, List[Tuple[int, Tuple[Tuple[str, str, str], ...]]]]] = {}


def _ap_steps_by_spell(spell_lookup) -> Dict[Any, List[Tuple[int, Tuple[Tuple[str, str, str], ...]]]]:
    """{spell id: [(AP, counter gates)]}, the rows changing a spell's AP cost at some counter values."""
    found = _AP_STEPS_CACHE.get(id(spell_lookup))
    if found is not None:
        return found
    found = {}
    for other in (spell_lookup or {}).values():
        for level in other.get("levels") or []:
            for effect in level.get("effects") or []:
                gates = tuple(CASTER_COUNTER_BRANCH.findall(str(effect.get("target_mask") or "")))
                if effect.get("effect_id") not in AP_COST_STEP_EFFECT_IDS or not gates:
                    continue
                step = (AP_COST_STEP_EFFECT_IDS[effect["effect_id"]] * int(effect.get("value") or 0),
                        gates)
                steps = found.setdefault((effect.get("dice") or {}).get("min"), [])
                if step not in steps:
                    steps.append(step)
    _AP_STEPS_CACHE.clear()
    _AP_STEPS_CACHE[id(spell_lookup)] = found
    return found


def _gate_literal(gates: Sequence[Tuple[str, str, str]]) -> Tuple[Tuple[str, int], ...]:
    return tuple((sign, int(value)) for _counter, sign, value in gates)


def _turn_counter(spell: Mapping[str, Any], row_gates: Sequence[Optional[Tuple[str, str, str]]],
                  buff_rows: Sequence[Tuple[int, Mapping[str, Any]]], level_count: int,
                  spell_lookup, read_at: Mapping[str, int],
                  row_values: Sequence[Any] = ()) -> Optional[Dict[str, Any]]:
    """{id, start, faces, buffs, ap, moves} of the caster counter the spell reads or moves, else None."""
    moves = [_counter_steps(spell.get("ankama_id"), level, spell_lookup)
             for level in (spell.get("levels") or [])[:level_count]]
    faces: Dict[Tuple[Tuple[str, str, str], ...], List[int]] = {}
    for index, gate in enumerate(row_gates):
        if gate:
            faces.setdefault((gate,), []).append(index)
    # One gated row is the tooltip at one value; faces with the same rows change nothing
    if len(faces) < 2 or len({repr([row_values[index] for index in indexes])
                              for indexes in faces.values()}) < 2:
        faces = {}
    for index, row in buff_rows:
        if row.get("gates"):
            faces.setdefault(tuple(row["gates"]), []).append(index)
    others = _gated_buff_rows_off_at_the_start(spell, level_count, spell_lookup)
    ap = _ap_steps_by_spell(spell_lookup).get(spell.get("ankama_id")) or []
    counters = ({gate[0] for gates in faces for gate in gates}
                | {gate[0] for row in others for gate in row["gates"]}
                | {gate[0] for _step, gates in ap for gate in gates}
                | {counter for steps in moves for counter, _step, _gates in steps}
                | {gate[0] for steps in moves for _counter, _step, gates in steps for gate in gates})
    if not counters:
        return None
    if len(counters) > 1:
        raise SystemExit("spell %s reads or moves counters %s; one counter a spell is modelled"
                         % (spell.get("ankama_id"), ", ".join(sorted(counters))))
    counter = next(iter(counters))
    start = dict(_counter_starts(spell_lookup, {counter}))
    start.update(read_at or {})
    if counter not in start:
        raise SystemExit("spell %s reads counter %s, whose start value the counter spell does not give"
                         % (spell.get("ankama_id"), counter))
    out: Dict[str, Any] = {"id": int(counter), "start": int(start[counter])}
    if faces:
        out["faces"] = [(_gate_literal(gates), indexes)
                        for gates, indexes in sorted(faces.items(), key=lambda item: item[1])]
    if others:
        out["buffs"] = [(_gate_literal(row["gates"]), row["token"], row["normal"], row["critical"])
                        for row in others]
    if ap:
        out["ap"] = [(_gate_literal(gates), step) for step, gates in ap]
    if any(moves):
        out["moves"] = [[(step, _gate_literal(gates)) for _counter, step, gates in steps]
                        for steps in moves]
    return out


def _counter_branches(spell: Mapping[str, Any]) -> Dict[str, Set[str]]:
    """{counter id: the values the bound scripts branch on}, read from their caster masks."""
    branches: Dict[str, Set[str]] = {}
    for script in spell.get("bound_scripts") or []:
        for counter, sign, value in CASTER_COUNTER_BRANCH.findall(
                str(script.get("caster_mask") or "")):
            branches.setdefault(counter, set()).add(sign + value)
    return branches


def _build_counter_branch_aggregates(
    spell: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    total_row_count: int,
) -> Optional[List[Tuple[str, List[int]]]]:
    """One row per branch of a caster counter (Bellaura size): the rows are its cases."""
    branches = _counter_branches(spell)
    if len(branches) != 1 or len(rows) < 2:
        return None
    if len(next(iter(branches.values()))) != len(rows):
        return None
    if len({(row.get("element"), row.get("situation"), row.get("triggers"))
            for row in rows}) != 1:
        return None
    if len({tuple(row.get("ranges") or ()) for row in rows}) != len(rows):
        return None
    aggregates = [("", [idx]) for idx in range(len(rows))]
    for idx in range(len(rows), total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


def _build_previewed_counter_aggregates(
    spell: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    total_row_count: int,
    spell_lookup: Optional[Mapping[int, Mapping[str, Any]]],
) -> Optional[List[Tuple[str, List[int]]]]:
    """Preview rows each gated on its own value of one caster counter: the rows are its cases."""
    if len(rows) < 2:
        return None
    gates = _row_counter_gates(spell, rows, spell_lookup)
    if None in gates or len(set(gates)) != len(gates) or len({gate[0] for gate in gates}) != 1:
        return None
    if len({(row.get("element"), row.get("triggers")) for row in rows}) != 1:
        return None
    aggregates = [("", [idx]) for idx in range(len(rows))]
    for idx in range(len(rows), total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


def _one_distance_from_the_centre(situation: Any) -> Optional[int]:
    """The distance a point or a ring zone covers, None for a zone covering several."""
    _mask, _sep, zone = str(situation or "").partition("|")
    try:
        shape, size, inner = (int(part) for part in zone.split(","))
    except ValueError:
        return None
    if shape == POINT_ZONE_SHAPE:
        return 0
    if shape == RING_ZONE_SHAPE and not inner:
        return size
    return None


def _build_situation_aggregates(
    rows: Sequence[Mapping[str, Any]],
    total_row_count: int,
) -> Optional[List[Tuple[str, List[int]]]]:
    """Rows in different situations (mask + zone) are cases, not extra hits."""
    groups: Dict[Any, List[int]] = {}
    for idx, row in enumerate(rows):
        situation = row.get("situation")
        if situation is None:
            return None
        groups.setdefault(situation, []).append(idx)
    if len(groups) < 2:
        return None
    seen: Dict[Any, Any] = {}
    for situation, indexes in groups.items():
        for idx in indexes:
            key = (rows[idx].get("element"), tuple(rows[idx].get("ranges") or ()))
            if seen.setdefault(key, situation) != situation:
                break
        else:
            continue
        break
    else:
        distances = [_one_distance_from_the_centre(situation) for situation in groups]
        if None in distances or len(set(distances)) != len(distances):
            return None
    aggregates = [("", sorted(indexes)) for _situation, indexes in
                  sorted(groups.items(), key=lambda pair: min(pair[1]))]
    for idx in range(len(rows), total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


def _split_on_target_condition(situation: Optional[str], pattern: str) -> Optional[Tuple[bool, str, str]]:
    """(target meets it, token parameter, rest of the situation), or None without the token."""
    mask, _sep, zone = str(situation or "").partition("|")
    tokens = [token.strip() for token in mask.split(",") if token.strip()]
    for position, token in enumerate(tokens):
        for meets, candidate in ((True, token), (False, token.swapcase())):
            match = re.fullmatch(pattern, candidate)
            if match:
                rest = ",".join(tokens[:position] + tokens[position + 1:])
                return meets, "".join(match.groups()), "%s|%s" % (rest, zone)
    return None


def _build_target_condition_aggregates(
    rows: Sequence[Mapping[str, Any]],
    total_row_count: int,
) -> Optional[List[Tuple[str, List[int]]]]:
    """A hit whose rows split on a target condition (shield, HP): one lands, the plain case first."""
    for pattern, meets_label, fails_label in TARGET_CONDITIONS:
        faces: Dict[bool, List[int]] = {True: [], False: []}
        cases: Dict[bool, Set[str]] = {True: set(), False: set()}
        parameters: Set[str] = set()
        for idx, row in enumerate(rows):
            split = _split_on_target_condition(row.get("situation"), pattern)
            if split is None:
                break
            meets, parameter, rest = split
            faces[meets].append(idx)
            cases[meets].add(rest)
            parameters.add(parameter)
        else:
            if (faces[True] and faces[False] and len(parameters) == 1
                    and cases[True] == cases[False]):
                parameter = parameters.pop()
                aggregates = [(fails_label.format(parameter), faces[False]),
                              (meets_label.format(parameter), faces[True])]
                for idx in range(len(rows), total_row_count):
                    aggregates.append(("", [idx]))
                return aggregates
    return None


def _build_summon_target_aggregates(
    rows: Sequence[Mapping[str, Any]],
    total_row_count: int,
) -> Optional[List[Tuple[str, List[int]]]]:
    """A hit with its own rows on summons: one face lands, the other targets first."""
    faces: Dict[bool, List[int]] = {False: [], True: []}
    rests: Set[Tuple[Tuple[str, ...], str]] = set()
    for idx, row in enumerate(rows):
        mask, _sep, zone = str(row.get("situation") or "").partition("|")
        tokens = [token.strip() for token in mask.split(",") if token.strip()]
        letters = {token for token in tokens if len(token) == 1}
        if not letters or letters & EVERY_FIGHTER_MASK_LETTERS:
            return None
        summons = letters <= SUMMON_MASK_LETTERS
        if not summons and letters & SUMMON_MASK_LETTERS:
            return None
        faces[summons].append(idx)
        rests.add((tuple(sorted(token for token in tokens if len(token) != 1)), zone))
    if not faces[False] or not faces[True] or len(rests) != 1:
        return None
    aggregates = [(SUMMON_FACE_LABELS[0], faces[False]),
                  (SUMMON_FACE_LABELS[1], faces[True])]
    for idx in range(len(rows), total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


def _mask_letters_and_hit(row: Mapping[str, Any]) -> Tuple[frozenset, Tuple[Any, ...]]:
    """(target letters, what else the row shares with the other targets of its hit)."""
    mask, _sep, zone = str(row.get("situation") or "").partition("|")
    tokens = [token.strip() for token in mask.split(",") if token.strip()]
    letters = frozenset(token for token in tokens if len(token) == 1)
    gates = tuple(sorted(token for token in tokens if len(token) != 1))
    return letters, (row.get("element"), bool(row.get("steals")),
                     row.get("triggers"), gates, zone)


def _rows_only_on_allies(
    normal_rows: Sequence[Mapping[str, Any]],
    crit_rows: Sequence[Mapping[str, Any]],
) -> Dict[int, str]:
    """{index: "on_ally"} for a hit's row on allies whose twin row lands on enemies."""
    on_enemies = set()
    for row in normal_rows:
        letters, hit = _mask_letters_and_hit(row)
        if letters == ENEMY_ONLY_MASK and not row.get("heals"):
            on_enemies.add(hit)
    held: Dict[int, str] = {}
    for idx, row in enumerate(normal_rows):
        if row.get("heals"):
            continue
        letters, hit = _mask_letters_and_hit(row)
        if letters not in ALLY_ONLY_MASKS or hit not in on_enemies:
            continue
        # The index is shared with the crit rows
        if crit_rows and (idx >= len(crit_rows)
                          or crit_rows[idx].get("situation") != row.get("situation")):
            continue
        held[idx] = "on_ally"
    return held


def _check_hand_held_ally_rows(ankama_id, normal_rows, listed):
    """Stop when a row held by hand as an ally row is not an ally-only row with an enemy twin of the same hit."""
    if not listed or not normal_rows or ankama_id in ALLY_ROWS_WITHOUT_AN_ENEMY_TWIN:
        return
    for idx, trigger in listed.items():
        if trigger != "on_ally":
            continue
        row = normal_rows[idx % len(normal_rows)]
        letters = _mask_letters_and_hit(row)[0]
        twin = any(_mask_letters_and_hit(other)[0] == ENEMY_ONLY_MASK
                   and other.get("element") == row.get("element")
                   and other.get("ranges") == row.get("ranges")
                   for other in normal_rows)
        if "a" not in letters or "A" in letters or not twin:
            raise RuntimeError(
                "row %d of spell %s is held as an ally row but no ally-only row twins an enemy "
                "row of the same hit" % (idx, ankama_id))


def _build_thrown_hit_aggregates(
    rows: Sequence[Mapping[str, Any]],
    crit_rows: Sequence[Mapping[str, Any]],
    total_row_count: int,
) -> Optional[List[Tuple[str, List[int]]]]:
    """A throw: the carried fighter takes its K row, any other target one area row of the same numbers."""
    if not any(CARRIED_MASK_LETTER in _mask_letters_and_hit(row)[0] for row in rows):
        return None
    if crit_rows and len(crit_rows) != len(rows):
        return None
    faces: Dict[Tuple[Any, ...], List[int]] = {}
    carried: Dict[Tuple[Any, ...], int] = {}
    for idx, row in enumerate(rows):
        letters, (element, steals, triggers, gates, _zone) = _mask_letters_and_hit(row)
        crit_ranges = tuple(crit_rows[idx].get("ranges") or ()) if crit_rows else ()
        key = (element, steals, bool(row.get("heals")), triggers, gates,
               bool(letters & ENEMY_ONLY_MASK), tuple(row.get("ranges") or ()),
               crit_ranges)
        faces.setdefault(key, []).append(idx)
        if CARRIED_MASK_LETTER in letters:
            carried[key] = carried.get(key, 0) + 1
    if any(carried.get(key) != 1 or len(indexes) < 2
           for key, indexes in faces.items()):
        return None
    aggregates = [("", [indexes[0]]) for indexes in
                  sorted(faces.values(), key=lambda indexes: indexes[0])]
    for idx in range(len(rows), total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


def _drawn_groups(
    spell: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    critical: bool,
) -> Optional[Dict[int, Any]]:
    """{row index: effect group} for the rows an effect with a chance writes; None if one is ambiguous."""
    groups: Dict[int, Any] = {}
    for level_idx, level in enumerate(spell.get("levels") or []):
        for effect in level.get("critical_effects" if critical else "effects") or []:
            metadata = effect.get("effect_metadata") or {}
            token = ELEMENT_ID_TO_TOKEN.get(effect.get("effect_element"))
            if (not effect.get("random") or metadata.get("category") != 2 or not token
                    or hp_share_of(metadata)):
                continue
            text = ((metadata.get("description") or {}).get("en") or "").lower()
            ranges = SpellTransformer._format_range(effect.get("dice"))
            matches = [
                idx for idx, row in enumerate(rows)
                if row.get("element") == token
                and bool(row.get("heals")) == ("heal" in text)
                and bool(row.get("steals")) == ("steal" in text)
                and str(row.get("situation") or "").partition("|")[0]
                == str(effect.get("target_mask") or "")
                and level_idx < len(row.get("ranges") or ())
                and row["ranges"][level_idx] == ranges]
            if len(matches) != 1 or groups.setdefault(
                    matches[0], effect.get("group")) != effect.get("group"):
                return None
    return groups


def _draw_odds(spell: Mapping[str, Any], critical: bool) -> List[Dict[Any, float]]:
    """Per level, {effect group: the chances of its effects added up}."""
    odds = []
    for level in spell.get("levels") or []:
        chances: Dict[Any, float] = {}
        for effect in level.get("critical_effects" if critical else "effects") or []:
            if effect.get("random"):
                group = effect.get("group")
                chances[group] = chances.get(group, 0.0) + float(effect["random"])
        odds.append(chances)
    return odds


def _drawn_runs(
    spell: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    crit_rows: Sequence[Mapping[str, Any]],
) -> Tuple[Optional[List[List[int]]], Optional[str]]:
    """(one run per kind of row, one face per effect group a cast draws, the hits first; why not)."""
    drawn = _drawn_groups(spell, rows, critical=False)
    if drawn is None:
        return None, "an effect matches no single row"
    if len(set(drawn.values())) < 2:
        if len(drawn) > 1 and any(
                abs(chances.get(group, 0.0) - 100) <= 1
                for chances in _draw_odds(spell, False) for group in set(drawn.values())):
            if len(drawn) == len(rows) and _alike_but_for_the_element(rows, crit_rows):
                return [list(range(len(rows)))], None
            return None, "one group draws one of its rows"
        return None, None
    if len(drawn) != len(rows):
        return None, "some of its rows are not drawn"
    if crit_rows and _drawn_groups(spell, crit_rows, critical=True) != drawn:
        return None, "its critical rows are drawn otherwise"
    for chances in _draw_odds(spell, False) + _draw_odds(spell, True):
        if chances and max(chances.values()) - min(chances.values()) > 0.01:
            return None, "its groups are drawn at unequal odds"
    group_ids = sorted(set(drawn.values()))
    if len(group_ids) == len(rows) and _alike_but_for_the_element(rows, crit_rows):
        return [list(range(len(rows)))], None
    runs: Dict[Tuple[Any, ...], Dict[Any, int]] = {}
    for idx, row in enumerate(rows):
        kind = (row.get("element"), bool(row.get("heals")), bool(row.get("steals")),
                row.get("situation"), row.get("triggers"))
        faces = runs.setdefault(kind, {})
        if drawn[idx] in faces:
            return None, "one group draws two rows of one kind"
        faces[drawn[idx]] = idx
    if any(sorted(faces) != group_ids for faces in runs.values()):
        return None, "a kind of row is missing from a group"
    ordered = sorted(runs.values(),
                     key=lambda faces: (all(rows[idx].get("heals") for idx in faces.values()),
                                        min(faces.values())))
    return [[faces[group] for group in group_ids] for faces in ordered], None


def _alike_but_for_the_element(
    rows: Sequence[Mapping[str, Any]],
    crit_rows: Sequence[Mapping[str, Any]],
) -> bool:
    """True when the rows differ by their element only, one row per element."""
    def shape(row):
        return (bool(row.get("heals")), bool(row.get("steals")), row.get("situation"),
                row.get("triggers"), tuple(row.get("ranges") or ()))

    elements = [row.get("element") for row in rows]
    if len(rows) < 2 or len(set(elements)) != len(elements):
        return False
    if crit_rows and (len(crit_rows) != len(rows)
                      or [row.get("element") for row in crit_rows] != elements
                      or len({shape(row) for row in crit_rows}) != 1):
        return False
    return len({shape(row) for row in rows}) == 1


def _build_drawn_aggregates(
    runs: Optional[Sequence[Sequence[int]]],
    base_row_count: int,
    total_row_count: int,
    elements: Sequence[str] = (),
) -> Optional[List[Tuple[str, List[int]]]]:
    if not runs:
        return None

    def head(run):
        faces = [elements[idx] for idx in run if idx < len(elements)]
        one_element_each = len(faces) == len(run) > 1 and len(set(faces)) == len(faces)
        return RANDOM_ELEMENT_LABEL if one_element_each else DRAWN_LABEL

    aggregates: List[Tuple[str, List[int]]] = [
        (head(run) if position == 0 else "", [idx])
        for run in runs for position, idx in enumerate(run)]
    for idx in range(base_row_count, total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


def _pair_buffs_with_their_draw(
    aggregates: Optional[List[Tuple[str, List[int]]]],
    drawn_runs: Optional[Sequence[Sequence[int]]],
    drawn: Mapping[int, Any],
    buff_rows: Sequence[Mapping[str, Any]],
    base_row_count: int,
) -> Optional[List[Tuple[str, List[int]]]]:
    """Each buff drawn with a face joins that face, so the cast lands one hit and its own buff."""
    if not aggregates or not drawn_runs or len(drawn_runs) != 1 or not drawn:
        return aggregates
    run = drawn_runs[0]
    face_of_group = {drawn.get(idx): position for position, idx in enumerate(run)}
    if len(face_of_group) != len(run):
        return aggregates
    joined: Dict[int, List[int]] = {}
    for offset, row in enumerate(buff_rows):
        group = row.get("group")
        if group is not None and group in face_of_group:
            joined.setdefault(face_of_group[group], []).append(base_row_count + offset)
    if not joined:
        return aggregates
    paired = {idx for indexes in joined.values() for idx in indexes}
    faces = {run[position]: indexes for position, indexes in joined.items()}
    return [(label, list(indexes) + faces.get(indexes[0], []))
            for label, indexes in aggregates
            if not (len(indexes) == 1 and indexes[0] in paired)]


def _whole_number(value: Any) -> Optional[int]:
    """An int, or the digit string a Dofus 2 row carries."""
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return value if isinstance(value, int) else None


def _own_base_damage_boosts(effects, ankama_id) -> List[Mapping[str, Any]]:
    return [effect for effect in effects or []
            if effect.get("effect_id") == MP_DAMAGE_EFFECT_ID
            and (effect.get("dice") or {}).get("min") == ankama_id]


def _boost_after_a_skipped_turn(spell: Mapping[str, Any], damage: Mapping[str, Any],
                                level_count: int) -> Tuple[Optional[List[int]], Optional[str]]:
    """(boost per grade of a listed spell's cast two turns later with no recast between, else None; why an unlisted one misreads)."""
    ankama_id = spell.get("ankama_id")
    levels = sorted(spell.get("levels") or [],
                    key=lambda lvl: ((lvl.get("grade") or 0), (lvl.get("level_id") or 0)))
    stackable = damage.get("stackable_damage") or {}
    quote = BOOSTS_AFTER_A_SKIPPED_TURN.get(ankama_id)
    if quote is None:
        waits = any(effect.get("delay")
                    for level in levels
                    for effect in _own_base_damage_boosts(level.get("effects"), ankama_id))
        if waits and any((cap or 0) > 1 for cap in stackable.get("max_stacks") or []):
            return None, "its base damage boost waits a turn, it is no stack of each cast"
        return None, None
    if quote.lower() not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; its rows were given one boosted copy "
                         "held for its cast two turns later on that sentence" % (ankama_id, quote))
    per_grade = []
    for level in levels:
        shapes = []
        for key in ("effects", "critical_effects"):
            effects = list(level.get(key) or [])
            boosts = _own_base_damage_boosts(effects, ankama_id)
            removals = [index for index, effect in enumerate(effects)
                        if effect.get("effect_id") == REMOVES_SPELL_EFFECTS_EFFECT_ID
                        and effect.get("value") == ankama_id
                        and _lands_on_cast(effect.get("triggers"))
                        and effect.get("target_mask") == "C"
                        and not effect.get("delay")]
            hits = [index for index, effect in enumerate(effects)
                    if (effect.get("effect_metadata") or {}).get("category") == 2]
            heal_boosts = [effect for effect in effects
                           if effect.get("effect_id") == HEAL_BOOST_EFFECT_ID
                           and (effect.get("dice") or {}).get("min") == ankama_id]
            if (len(boosts) != 1 or len(heal_boosts) != 1
                    or any(heal_boosts[0].get(key) != boosts[0].get(key)
                           for key in ("delay", "duration", "target_mask", "value"))
                    or boosts[0].get("delay") != BOOST_DELAY
                    or boosts[0].get("duration") != BOOST_DURATION
                    or boosts[0].get("target_mask") != "C"
                    or not _lands_on_cast(boosts[0].get("triggers"))
                    or not isinstance(boosts[0].get("value"), int) or boosts[0]["value"] <= 0
                    or len(removals) != 1 or not hits or removals[0] < max(hits)):
                shapes.append(None)
            else:
                shapes.append(boosts[0]["value"])
        if None in shapes or len(set(shapes)) != 1:
            raise SystemExit("spell %s: its rows no longer boost only its cast two turns "
                             "later, removed by a recast" % ankama_id)
        per_grade.append(shapes[0])
    if (len(per_grade) != level_count
            or stackable.get("per_stack") not in (None, per_grade)):
        raise SystemExit("spell %s: its rows no longer boost only its cast two turns "
                         "later, removed by a recast" % ankama_id)
    return per_grade, None


def _boosted_copy(row: Mapping[str, Any], per_grade: Sequence[int]) -> Dict[str, Any]:
    """The row as the boosted cast lands it, each grade's range raised by its boost."""
    raised = dict(row)
    ranges = []
    for index, literal in enumerate(row.get("ranges") or []):
        low, high = _parse_damage_literal(str(literal))
        ranges.append(_format_damage_literal(low + per_grade[index], high + per_grade[index]))
    raised["ranges"] = ranges
    return raised


def _one_boost_for_the_next_casts(spell: Mapping[str, Any], damage: MutableMapping[str, Any],
                                  level_count: int) -> Optional[str]:
    """A listed spell's one boost of its next casts as a one-stack ladder; why an unlisted one misreads."""
    ankama_id = spell.get("ankama_id")
    levels = sorted(spell.get("levels") or [],
                    key=lambda lvl: ((lvl.get("grade") or 0), (lvl.get("level_id") or 0)))
    if ankama_id not in ONE_BOOST_RECASTS or ankama_id not in RECAST_STACKS:
        lasting = any(not effect.get("delay") and effect.get("duration")
                      and _lands_on_cast(effect.get("triggers"))
                      for level in levels
                      for effect in _own_base_damage_boosts(level.get("effects"), ankama_id))
        recast = any(level.get("max_cast_per_turn") != 1 and level.get("max_cast_per_target") != 1
                     for level in levels)
        if lasting and recast and not damage.get("stackable_damage"):
            return "its next casts take a boost of its damage that no row lands"
        return None
    per_stack = []
    for level in levels:
        shapes = []
        for key in ("effects", "critical_effects"):
            boosts = _own_base_damage_boosts(level.get(key), ankama_id)
            if (len(boosts) != 1 or boosts[0].get("delay") or not boosts[0].get("duration")
                    or not _lands_on_cast(boosts[0].get("triggers"))
                    or boosts[0].get("target_mask") not in ("c", "C")
                    or not (_whole_number(boosts[0].get("value")) or 0) > 0
                    or level.get("max_stack") != 1):
                shapes.append(None)
            else:
                shapes.append(_whole_number(boosts[0]["value"]))
        if None in shapes or len(set(shapes)) != 1:
            break
        per_stack.append(shapes[0])
    template = damage.get("stackable_damage")
    # Dofus 2 templates carry the boost with no stack cap
    uncapped_copy = bool(template) and template.get("per_stack") == per_stack and all(
        cap is None for cap in template.get("max_stacks") or [])
    if (len(per_stack) != len(levels) or len(per_stack) != level_count
            or (template and not uncapped_copy) or len(damage.get("normal") or []) != 1):
        raise SystemExit("spell %s: its rows no longer leave one boost of its damage for "
                         "its next casts" % ankama_id)
    damage["stackable_damage"] = {"per_stack": per_stack, "max_stacks": [1] * level_count}
    return None


def _caster_lacks(mask) -> set:
    """States a target mask's *e<id> tokens forbid the caster to hold."""
    tokens = [token.strip() for token in str(mask or "").split(",")]
    return {int(token[2:]) for token in tokens if token[:2] == "*e" and token[2:].isdigit()}


def _one_stack_from_its_own_state(spell: Mapping[str, Any], damage: MutableMapping[str, Any],
                                  level_count: int) -> Optional[str]:
    """A listed spell's damage boost, locked by the caster state it gives, as a one-stack ladder; why an unlisted one misreads."""
    ankama_id = spell.get("ankama_id")
    levels = sorted(spell.get("levels") or [],
                    key=lambda lvl: ((lvl.get("grade") or 0), (lvl.get("level_id") or 0)))
    template = damage.get("stackable_damage") or {}

    def _locked(level) -> bool:
        for key in ("effects", "critical_effects"):
            effects = level.get(key) or []
            boosts = _own_base_damage_boosts(effects, ankama_id)
            given = {effect.get("value") for effect in effects
                     if effect.get("effect_id") == APPLIES_STATE_EFFECT_ID
                     and _lands_on_cast(effect.get("triggers")) and not effect.get("delay")
                     and "C" in str(effect.get("target_mask") or "").split(",")}
            if not boosts or any(not _caster_lacks(boost.get("target_mask")) & given
                                 for boost in boosts):
                return False
        return True

    locked = bool(levels) and all(_locked(level) for level in levels)
    climbs = any((cap or 0) > 1 for cap in template.get("max_stacks") or [])
    quote = ONE_STACK_FROM_ITS_OWN_STATE.get(ankama_id)
    if quote is None:
        if locked and climbs:
            return "its damage boost gives the caster a state that forbids it, yet its ladder climbs past one stack"
        return None
    if quote.lower() not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; its ladder was cut to one stack on "
                         "that sentence" % (ankama_id, quote))
    if (not locked or not climbs or len(levels) != level_count
            or len(template.get("per_stack") or []) != level_count
            or any(level.get("max_stack") != 1 for level in levels)):
        raise SystemExit("spell %s: its rows no longer lock its damage boost with the "
                         "caster state it gives" % ankama_id)
    damage["stackable_damage"] = dict(template, max_stacks=[1] * level_count, one_stack=True)
    return None


def _applied_boost_cap(level: Mapping[str, Any], ankama_id: Any, boost: Any,
                       spell_lookup: Mapping[int, Mapping[str, Any]]) -> Any:
    """max_stack of the grade whose row the fight applies for this grade's boost: its own, else the one it casts on the caster."""
    if any(not _client_only(row) for row in _own_base_damage_boosts(level.get("effects"), ankama_id)):
        return level.get("max_stack")
    caps = set()
    for effect in level.get("effects") or []:
        if not _casts_now(effect) or _mask_tokens(effect) != ["C"]:
            continue
        dice = effect.get("dice") or {}
        for child_level in (spell_lookup.get(dice.get("min")) or {}).get("levels") or []:
            if child_level.get("grade") == dice.get("max") and any(
                    not _client_only(row) and row.get("value") == boost and not row.get("delay")
                    and _lands_on_cast(row.get("triggers")) and "C" in _mask_tokens(row)
                    for row in _own_base_damage_boosts(child_level.get("effects"), ankama_id)):
                caps.add(child_level.get("max_stack"))
    return caps.pop() if len(caps) == 1 else None


def _recast_caps_from_max_stack(spell: Mapping[str, Any], damage: MutableMapping[str, Any],
                                level_count: int,
                                spell_lookup: Optional[Mapping[int, Mapping[str, Any]]] = None
                                ) -> None:
    """A listed growing spell's template with no stack cap, capped at the max_stack of the grade that applies each grade's boost."""
    ankama_id = spell.get("ankama_id")
    template = damage.get("stackable_damage")
    if (ankama_id not in RECAST_STACKS or ankama_id in ONE_BOOST_RECASTS or not template
            or any(cap is not None for cap in template.get("max_stacks") or [])):
        return
    levels = sorted(spell.get("levels") or [],
                    key=lambda lvl: ((lvl.get("grade") or 0), (lvl.get("level_id") or 0)))
    per_stack = template.get("per_stack") or []
    caps = [_applied_boost_cap(level, ankama_id, boost, spell_lookup or {})
            for level, boost in zip(levels, per_stack)]
    if (len(levels) != level_count or len(per_stack) != level_count
            or any(not isinstance(cap, int) or cap < 1 for cap in caps)):
        raise SystemExit("spell %s: its grades no longer cap the boost each cast stacks"
                         % ankama_id)
    damage["stackable_damage"] = dict(template, max_stacks=caps)


def _boost_from_a_card_drawn(spell: Mapping[str, Any], damage: MutableMapping[str, Any], level_count: int,
                             spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]) -> None:
    """A listed spell's boost of its later casts, given once by the card its cast draws, as a one-stack ladder."""
    ankama_id = spell.get("ankama_id")
    if ankama_id not in _MODERN_CARD_RECASTS or ankama_id not in RECAST_STACKS:
        return
    per_stack = []
    for level in spell.get("levels") or []:
        drawn = []
        for key in ("effects", "critical_effects"):
            found = []
            for effect in _rows_the_game_runs(level, key):
                card = _level_run(effect, spell_lookup or {})
                if (card is None or not _lands_on_cast(effect.get("triggers")) or effect.get("delay")
                        or effect.get("random") or "C" not in _mask_tokens(effect)):
                    continue
                rows = _rows_the_game_runs(card)
                given = {row.get("value") for row in rows if row.get("effect_id") == APPLIES_STATE_EFFECT_ID}
                found += [row["value"] for row in rows if row.get("effect_id") == MP_DAMAGE_EFFECT_ID
                          and (row.get("dice") or {}).get("min") == ankama_id
                          and _caster_lacks(row.get("target_mask")) & given]
            drawn.append(found)
        if len(drawn[0]) != 1 or drawn[0] != drawn[1] or damage.get("stackable_damage"):
            raise SystemExit("spell %s: the one card its cast draws no longer raises its damage" % ankama_id)
        per_stack += drawn[0]
    if len(per_stack) != level_count:
        raise SystemExit("spell %s: its grades no longer draw one card each" % ankama_id)
    damage["stackable_damage"] = {"per_stack": per_stack, "max_stacks": [1] * level_count, "one_stack": True}


def _boosts_for_the_rest_of_the_turn(spell: Mapping[str, Any], damage: MutableMapping[str, Any],
                                     level_count: int) -> None:
    """A listed spell's boost of its later casts this turn as a ladder of one Stack per cast."""
    ankama_id = spell.get("ankama_id")
    if ankama_id not in TURN_LONG_RECASTS or ankama_id not in RECAST_STACKS:
        return
    levels = sorted(spell.get("levels") or [],
                    key=lambda lvl: ((lvl.get("grade") or 0), (lvl.get("level_id") or 0)))
    per_stack: List[int] = []
    caps: List[int] = []
    for level in levels:
        shapes = []
        for key in ("effects", "critical_effects"):
            effects = level.get(key) or []
            boosts = _own_base_damage_boosts(effects, ankama_id)
            removals = [effect for effect in effects
                        if effect.get("effect_id") == REMOVES_SPELL_EFFECTS_EFFECT_ID
                        and effect.get("value") == ankama_id]
            if (len(boosts) != 1 or boosts[0].get("delay") or boosts[0].get("duration") != 1
                    or boosts[0].get("triggers") != "I" or boosts[0].get("target_mask") != "C"
                    or _client_only(boosts[0])
                    or not isinstance(boosts[0].get("value"), int) or boosts[0]["value"] <= 0
                    or len(removals) != 1 or removals[0].get("triggers") != "TE"
                    or removals[0].get("target_mask") != "C" or removals[0].get("delay")):
                shapes.append(None)
            else:
                shapes.append(boosts[0]["value"])
        casts = level.get("max_cast_per_turn")
        if (None in shapes or len(set(shapes)) != 1 or level.get("max_stack") != -1
                or not isinstance(casts, int) or casts < 2):
            break
        per_stack.append(shapes[0])
        caps.append(casts - 1)
    if (len(per_stack) != len(levels) or len(per_stack) != level_count
            or damage.get("stackable_damage") or len(damage.get("normal") or []) != 1):
        raise SystemExit("spell %s: its rows no longer boost each of its later casts until "
                         "its turn ends" % ankama_id)
    damage["stackable_damage"] = {"per_stack": per_stack, "max_stacks": caps}


def _boosts_on_a_later_cast(spell: Mapping[str, Any], damage: Mapping[str, Any],
                            level_count: int) -> Tuple[List[Tuple[str, List[int]]], Optional[str]]:
    """([(trigger, boost per grade)] one cast leaves on the spell's later casts, read from its delayed boosts of itself; why they misread)."""
    ankama_id = spell.get("ankama_id")
    levels = sorted(spell.get("levels") or [],
                    key=lambda lvl: ((lvl.get("grade") or 0), (lvl.get("level_id") or 0)))
    if (ankama_id in BOOSTS_AFTER_A_SKIPPED_TURN
            or not any(effect.get("delay") and not _client_only(effect)
                       for level in levels
                       for effect in _own_base_damage_boosts(level.get("effects"), ankama_id))):
        return [], None
    if LATER_CAST_CARD_WORDS not in str(spell.get("description_fr") or "").lower():
        return [], ("its later casts take a boost of its damage its card does not name (%r)"
                    % LATER_CAST_CARD_WORDS)
    problem = "its rows no longer boost only its later casts"
    delays: Optional[List[int]] = None
    per_delay: Dict[int, List[int]] = {}
    for level in levels:
        shapes = []
        for key in ("effects", "critical_effects"):
            effects = list(level.get(key) or [])
            shape: Optional[Dict[int, int]] = {}
            for boost in _own_base_damage_boosts(effects, ankama_id):
                value = boost.get("value")
                if (boost.get("delay") not in CAST_TURNS_LATER or _client_only(boost)
                        or boost["delay"] < (level.get("min_cast_interval") or 0)
                        or boost.get("duration") != 1 or boost.get("target_mask") != "C"
                        or not _lands_on_cast(boost.get("triggers"))
                        or not isinstance(value, int) or value <= 0 or boost["delay"] in shape):
                    shape = None
                    break
                shape[boost["delay"]] = value
            if (not shape or any(effect.get("effect_id") in (REMOVES_SPELL_EFFECTS_EFFECT_ID,
                                                              HEAL_BOOST_EFFECT_ID)
                                 and ankama_id in (effect.get("value"),
                                                   (effect.get("dice") or {}).get("min"))
                                 for effect in effects)):
                shape = None
            shapes.append(shape)
        if None in shapes or shapes[0] != shapes[1]:
            return [], problem
        if delays is None:
            delays = sorted(shapes[0])
        if sorted(shapes[0]) != delays:
            return [], problem
        for delay, value in shapes[0].items():
            per_delay.setdefault(delay, []).append(value)
    caps = (damage.get("stackable_damage") or {}).get("max_stacks") or []
    if (not delays or len(levels) != level_count
            or any(isinstance(cap, int) and cap > 1 for cap in caps)
            or len(damage.get("normal") or []) != 1 or len(damage.get("critical") or []) != 1):
        return [], problem
    return [(CAST_TURNS_LATER[delay], per_delay[delay]) for delay in delays], None


def _state_boost_shape(effects: Sequence[Mapping[str, Any]], ankama_id: Any,
                       spell_lookup: Mapping[int, Mapping[str, Any]]) -> Optional[int]:
    """The boost a spell cast only on a target at a state gives these rows before their hit, if nothing else raises them."""
    own = _own_base_damage_boosts(effects, ankama_id)
    hits = [index for index, effect in enumerate(effects)
            if (effect.get("effect_metadata") or {}).get("category") == 2]
    casts = []
    for index, effect in enumerate(effects):
        if effect.get("effect_id") not in CASTS_A_SPELL_EFFECT_IDS:
            continue
        dice = effect.get("dice") or {}
        child = spell_lookup.get(dice.get("min")) or {}
        raises = [boost for child_level in child.get("levels") or []
                  if child_level.get("grade") == dice.get("max")
                  for boost in _own_base_damage_boosts(child_level.get("effects"), ankama_id)]
        if raises:
            casts.append((index, effect, raises))
    if len(own) != 1 or not _client_only(own[0]) or not casts or not hits:
        return None
    value = own[0].get("value")
    for index, effect, raises in casts:
        required, forbidden = _gate_states(effect.get("target_mask"))
        if (len(required) != 1 or forbidden or index > min(hits) or len(raises) != 1
                or any(token.startswith("*")
                       for token in str(effect.get("target_mask") or "").split(","))
                or not _lands_on_cast(effect.get("triggers")) or effect.get("delay")
                or effect.get("random") or _client_only(effect) or _client_only(raises[0])):
            return None
    for boost in [own[0]] + [raises[0] for _index, _effect, raises in casts]:
        if (boost.get("delay") or boost.get("duration") != STATE_BOOST_DURATION
                or boost.get("target_mask") != "C" or not _lands_on_cast(boost.get("triggers"))
                or boost.get("value") != value):
            return None
    return value if isinstance(value, int) and value > 0 else None


def _boost_from_a_target_state(spell: Mapping[str, Any], damage: Mapping[str, Any], level_count: int,
                               spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                               ) -> Optional[List[int]]:
    """Boost per grade a listed spell's casts take once one of them lands on a target at a state."""
    ankama_id = spell.get("ankama_id")
    quote = BOOSTS_FROM_A_TARGET_STATE.get(ankama_id)
    if quote is None:
        return None
    if quote.lower() not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; its rows were given one boosted copy "
                         "held for a target at that state on that sentence" % (ankama_id, quote))
    problem = ("spell %s: its rows no longer boost it only from a cast on a target at a state"
               % ankama_id)
    levels = sorted(spell.get("levels") or [],
                    key=lambda lvl: ((lvl.get("grade") or 0), (lvl.get("level_id") or 0)))
    per_grade = []
    for level in levels:
        shapes = {_state_boost_shape(list(level.get(key) or []), ankama_id, spell_lookup or {})
                  for key in ("effects", "critical_effects")}
        if None in shapes or len(shapes) != 1 or level.get("max_stack") != 1:
            raise SystemExit(problem)
        per_grade.append(shapes.pop())
    stackable = damage.get("stackable_damage") or {}
    if (len(per_grade) != level_count or len(damage.get("normal") or []) != 1
            or len(damage.get("critical") or []) != 1
            or stackable.get("per_stack") not in (None, per_grade)):
        raise SystemExit(problem)
    return per_grade


def _recast_ladder(aggregates, conditional) -> List[Tuple[str, List[int]]]:
    """The groups the casts of a growing spell land in turn; groups of held-back rows stay out."""
    held = set(conditional or {})
    return [(label, list(indices)) for label, indices in aggregates or []
            if not set(indices) <= held]


def _removes_its_own_effects(spell: Mapping[str, Any]) -> bool:
    """Whether every grade's cast removes what the spell's earlier casts left on the enemy."""
    ankama_id = spell.get("ankama_id")
    levels = spell.get("levels") or []
    return bool(levels) and all(
        any(effect.get("effect_id") == REMOVES_SPELL_EFFECTS_EFFECT_ID
            and effect.get("value") == ankama_id
            and _lands_on_cast(effect.get("triggers"))
            and "A" in str(effect.get("target_mask") or "").split(",")
            for effect in level.get("effects") or [])
        for level in levels)


def _gate_states(mask) -> Tuple[set, set]:
    """(states a target mask requires, states it forbids), from its E<id> and e<id> tokens."""
    tokens = [token.strip() for token in str(mask or "").split(",")]
    return ({int(token[1:]) for token in tokens if token[:1] == "E" and token[1:].isdigit()},
            {int(token[1:]) for token in tokens if token[:1] == "e" and token[1:].isdigit()})


def _recast_gates_follow_the_casts(spell: Mapping[str, Any], ladder, rows, late) -> bool:
    """Whether the groups, in order, are gated by the states the cast before leaves on the enemy."""
    masks = []
    for _label, indices in ladder:
        own = [index for index in indices if index not in late]
        if len(own) != 1 or own[0] >= len(rows):
            return False
        masks.append(str(rows[own[0]].get("situation") or "").split("|")[0])
    gates = [_gate_states(mask) for mask in masks]
    states = [next(iter(required)) if len(required) == 1 else None
              for required, _forbidden in gates[1:]]
    if (gates[0][0] or None in states or len(set(states)) != len(states)
            or gates[0][1] != set(states) or any(forbidden for _required, forbidden in gates[1:])):
        return False
    return all(
        any(effect.get("effect_id") == APPLIES_STATE_EFFECT_ID
            and effect.get("value") == state
            and effect.get("target_mask") == masks[position]
            for effect in level.get("effects") or [])
        for position, state in enumerate(states)
        for level in spell.get("levels") or [])


def _held_rows_apart(aggregates, held):
    """The groups without the state that gates them, each held-back row in a group of its own."""
    ladder = [("" if label.startswith("State ") else label,
               [index for index in indices if index not in held] or list(indices))
              for label, indices in aggregates]
    covered = {index for _label, indices in ladder for index in indices}
    return ladder + [("", [index]) for index in sorted(held - covered)]


def _label_the_recast_ladder(spell: Mapping[str, Any], aggregates, conditional):
    """A listed growing spell's unlabelled cast groups named Stack 0, Stack 1, ... in cast order."""
    if spell.get("ankama_id") not in RECAST_STACKS or not aggregates:
        return aggregates
    held = set(conditional or {})
    if spell.get("ankama_id") in STATE_GATED_RECASTS:
        aggregates = _held_rows_apart(aggregates, held)
    if any(label for label, _indices in _recast_ladder(aggregates, conditional)):
        return aggregates
    labelled: List[Tuple[str, List[int]]] = []
    casts = 0
    for label, indices in aggregates:
        if set(indices) <= held:
            labelled.append((label, list(indices)))
        else:
            labelled.append(("Stack %d" % casts, list(indices)))
            casts += 1
    return labelled


def _portal_buff_values(level: Mapping[str, Any], token: str) -> Tuple[List[int], List[int]]:
    """(values through a portal, values cast directly) of one buff token on a level."""
    through: List[int] = []
    direct: List[int] = []
    for effect in level.get("effects") or []:
        if _stat_buff_token(effect) != token:
            continue
        value = _format_buff_value(effect.get("dice"))
        if not value or not value.isdigit():
            continue
        letters = set(_mask_tokens(effect))
        if THROUGH_A_PORTAL_MASK_LETTER in letters:
            through.append(int(value))
        elif NOT_THROUGH_A_PORTAL_MASK_LETTER in letters:
            direct.append(int(value))
    return through, direct


def _buffs_with_a_portal_twin(spell: Mapping[str, Any]) -> Set[str]:
    """Buff tokens a level lists both through a portal and cast directly."""
    tokens = {_stat_buff_token(effect) for level in spell.get("levels") or []
              for effect in level.get("effects") or []} - {None}
    return {token for token in tokens
            if any(all(_portal_buff_values(level, token))
                   for level in spell.get("levels") or [])}


def _label_the_portal_buffs(spell: Mapping[str, Any], aggregates, elements, non_crit):
    """The counted buff rows grouped under the label that says they are the portal's value."""
    ankama_id = spell.get("ankama_id")
    twins = _buffs_with_a_portal_twin(spell)
    if not twins:
        return aggregates
    if PORTAL_CARD_WORDS not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s lists a buff through a portal beside a direct one, but its "
                         "card no longer says %r" % (ankama_id, PORTAL_CARD_WORDS))
    rows = [index for index, element in enumerate(elements)
            if str(element).strip("'\"").startswith("buff")]
    if (aggregates or not rows or len(rows) != len(non_crit)
            or {str(elements[index]).strip("'\"") for index in rows} != twins):
        raise SystemExit("spell %s: its rows are no longer only portal buffs with no group of "
                         "their own" % ankama_id)
    for index in rows:
        token = str(elements[index]).strip("'\"")
        for level_index, counted in enumerate(non_crit[index]):
            through, direct = _portal_buff_values((spell.get("levels") or [])[level_index], token)
            if (len(through) != 1 or not direct or str(through[0]) != str(counted)
                    or through[0] <= max(direct)):
                raise SystemExit("spell %s: the counted %s is no longer the higher portal value "
                                 "of its rows" % (ankama_id, token))
    return [(PORTAL_BUFF_LABEL, rows)]


def _stacks_on_recast(spell: Mapping[str, Any], aggregates, conditional, delayed,
                      rows=()) -> bool:
    """Whether each cast of the turn lands the next Stack group, checked on the listed spells."""
    ankama_id = spell.get("ankama_id")
    quote = RECAST_STACKS.get(ankama_id)
    if quote is None:
        return False
    if quote.lower() not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; each of its casts was made to land "
                         "the next Stack group on that sentence" % (ankama_id, quote))
    ladder = _recast_ladder(aggregates, conditional)
    labels = [label for label, _indices in ladder]
    covered = {index for _label, indices in ladder for index in indices}
    late = set(delayed or {})
    if (len(labels) < 2 or labels != ["Stack %d" % count for count in range(len(labels))]
            or any(len(set(indices) - late) != 1 or len(set(indices) & late) > 1
                   for _label, indices in ladder)
            or covered & set(conditional or {}) or late - covered
            or (ankama_id in STATE_GATED_RECASTS
                and not _recast_gates_follow_the_casts(spell, ladder, rows, late))
            or (late and not _removes_its_own_effects(spell))):
        raise SystemExit("spell %s: its rows are no longer one Stack group per cast"
                         % ankama_id)
    return True


def _rows_the_game_runs(level: Mapping[str, Any], key: str = "effects") -> List[Mapping[str, Any]]:
    return [effect for effect in level.get(key) or [] if not _client_only(effect)]


def _level_run(effect: Mapping[str, Any], spell_lookup: Mapping[int, Mapping[str, Any]]
               ) -> Optional[Mapping[str, Any]]:
    return _child_level(effect, spell_lookup) if effect.get("effect_id") in CASTS_A_SPELL_EFFECT_IDS else None


def _states_held(effect: Mapping[str, Any]) -> frozenset:
    return frozenset(int(state) for state in
                     re.findall(r"(?:^|,)\*?E(\d+)", str(effect.get("target_mask") or "")))


def _raises_by_hand(level: Mapping[str, Any], spell_lookup: Mapping[int, Mapping[str, Any]],
                    seen: Set[int]) -> Set[Tuple[frozenset, int, int]]:
    """{(states asked, spell, base damage it gains)} of a level and of every level it runs."""
    found = set()
    for effect in _rows_the_game_runs(level):
        if effect.get("effect_id") == MP_DAMAGE_EFFECT_ID:
            found.add((_states_held(effect), (effect.get("dice") or {}).get("min"), effect.get("value") or 0))
        run = _level_run(effect, spell_lookup)
        if run is not None and id(run) not in seen:
            found |= _raises_by_hand(run, spell_lookup, seen | {id(run)})
    return found


def _drawn_hits_at(level: Mapping[str, Any], key: str, spell_lookup: Mapping[int, Mapping[str, Any]],
                   label: str) -> Tuple[int, Dict[str, List[List[int]]]]:
    """(draws, {element: [[base damage, draws landing it], ...]}) of a cast with an empty hand."""
    deck, taken, hits = None, 0, {}
    for effect in _rows_the_game_runs(level, key):
        run = _level_run(effect, spell_lookup)
        if run is None:
            continue
        groups: Dict[Any, List[Mapping[str, Any]]] = {}
        for row in _rows_the_game_runs(run):
            if row.get("random"):
                groups.setdefault(row.get("group"), []).append(row)
        if groups:
            if deck not in (None, groups):
                raise SystemExit("%s: its draws are not all from one deck" % label)
            deck, taken = groups, taken + 1
            continue
        for row in _rows_the_game_runs(run, key):
            if ELEMENT_ID_TO_TOKEN.get(row.get("effect_element")) and _states_held(row):
                hits[(effect.get("dice") or {}).get("min")] = row
    if not deck or not hits or len({round(sum(row["random"] for row in rows), 3) for rows in deck.values()}) != 1:
        raise SystemExit("%s: its cards are no longer drawn alike" % label)
    cards, bonuses = [], set()
    for rows in deck.values():
        runs = [run for run in (_level_run(row, spell_lookup) for row in rows) if run is not None]
        if len(runs) != 1:
            raise SystemExit("%s: a draw no longer gives one card" % label)
        raises = _raises_by_hand(runs[0], spell_lookup, {id(runs[0])})
        bonuses |= {raised for raised in raises if raised[0] and raised[1] in hits}
        cards.append((frozenset(row.get("value") for row in _rows_the_game_runs(runs[0])
                                if row.get("effect_id") == APPLIES_STATE_EFFECT_ID),
                      {target: value for states, target, value in raises if not states}))
    out: Dict[str, Dict[int, int]] = {}
    for hand, draws in Counter(map(frozenset, itertools.product(range(len(cards)), repeat=taken))).items():
        held = frozenset().union(*(cards[card][0] for card in hand))
        for target, hit in hits.items():
            if not _states_held(hit) <= held:
                continue
            dice = hit.get("dice") or {}
            if (dice.get("max") or 0) > (dice.get("min") or 0):
                raise SystemExit("%s: the hit of a suit rolls dice" % label)
            base = ((dice.get("min") or 0) + sum(cards[card][1].get(target, 0) for card in hand)
                    + sum(value for states, spell, value in bonuses if spell == target and states <= held))
            element = ELEMENT_ID_TO_TOKEN[hit.get("effect_element")]
            ways = out.setdefault(element, {})
            ways[base] = ways.get(base, 0) + draws
    return len(cards) ** taken, {element: [list(pair) for pair in sorted(ways.items())]
                                 for element, ways in out.items()}


def _drawn_hits(spell: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
                crit_rows: Sequence[Mapping[str, Any]],
                spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]) -> Optional[Dict[str, Any]]:
    """What each row of a spell that draws cards lands, checked against the least and the most its card shows."""
    if not _checked_quote(spell, DRAWN_HANDS):
        return None
    label = "spell %s" % spell.get("ankama_id")
    out: Dict[str, Any] = {}
    for key, name, shown in (("effects", "normal", rows), ("critical_effects", "critical", crit_rows)):
        read = [_drawn_hits_at(level, key, spell_lookup or {}, label) for level in spell.get("levels") or []]
        if any(other != read[0] for other in read):
            raise SystemExit("%s: its grades no longer draw the same damage" % label)
        out["draws"], by_element = read[0]
        out[name] = [by_element.get(row.get("element")) or [] for row in shown]
        if len(by_element) != len(shown) or any(
                value != _format_damage_literal(hits[0][0], hits[-1][0])
                for row, hits in zip(shown, out[name]) for value in row.get("ranges") or []):
            raise SystemExit("%s: its cards no longer give the damage its card shows" % label)
    return out


def _build_one_element_aggregates(
    spell: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    crit_rows: Sequence[Mapping[str, Any]],
    total_row_count: int,
    buff_rows: Sequence[Mapping[str, Any]] = (),
) -> Optional[List[Tuple[str, List[int]]]]:
    """Rows alike but for their element are the faces of one hit, each with the characteristic of its element; the hits first."""
    ankama_id = spell.get("ankama_id")
    quote = ONE_ELEMENT_FACES.get(ankama_id)
    if quote is None:
        return None
    if quote.lower() not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; its element rows were made the "
                         "faces of one hit on that sentence" % (ankama_id, quote))
    runs: Dict[Tuple[Any, ...], List[int]] = {}
    for idx, row in enumerate(rows):
        kind = (bool(row.get("heals")), bool(row.get("steals")), row.get("situation"),
                row.get("triggers"), tuple(row.get("ranges") or ()),
                tuple((crit_rows[idx].get("ranges") or ()) if idx < len(crit_rows) else ()))
        runs.setdefault(kind, []).append(idx)
    for indexes in runs.values():
        elements = [rows[idx].get("element") for idx in indexes]
        if len(indexes) < 2 or len(set(elements)) != len(elements):
            raise SystemExit("spell %s: its rows are no longer one per element"
                             % ankama_id)
    if crit_rows and len(crit_rows) != len(rows):
        raise SystemExit("spell %s: its critical rows are not its normal ones"
                         % ankama_id)
    aggregates: List[Tuple[str, List[int]]] = []
    for indexes in sorted(runs.values(),
                          key=lambda indexes: (all(rows[idx].get("heals") for idx in indexes),
                                               indexes[0])):
        aggregates.extend((BEST_ELEMENT_LABEL if position == 0 else "", [idx])
                          for position, idx in enumerate(indexes))
    if buff_rows:
        faces = {rows[group[0]].get("element"): group for _label, group in aggregates}
        buffed = [ELEMENT_OF_A_BUFF.get(row["token"]) for row in buff_rows]
        if len(runs) != 1 or sorted(faces) != sorted(map(str, buffed)):
            raise SystemExit("spell %s: its buffs are no longer one per element" % ankama_id)
        for idx, element in enumerate(buffed, len(rows)):
            faces[element].append(idx)
    for idx in range(len(rows) + len(buff_rows), total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


def _give_the_rows_of_the_spell_run(spell: Mapping[str, Any], rows: Sequence[Dict[str, Any]],
                                    spell_lookup: Optional[Mapping[int, Mapping[str, Any]]],
                                    critical: bool) -> None:
    """Writes on the cast row and the pushback row what the spell the cast runs deals."""
    ankama_id = spell.get("ankama_id")
    child_id = HIT_BY_ANOTHER_SPELL.get(ankama_id)
    if child_id is None or not spell_lookup:
        return
    key = "critical_effects" if critical else "effects"
    grades = {level.get("grade"): level.get(key) or level.get("effects") or []
              for level in (spell_lookup.get(child_id) or {}).get("levels") or []}

    def runs(effects, on_cast):
        return {effect["dice"]["max"] for effect in effects
                if effect.get("effect_id") in CASTS_A_SPELL_EFFECT_IDS
                and (effect.get("dice") or {}).get("min") == child_id
                and _lands_on_cast(effect.get("triggers")) == on_cast}

    def hit(effects, element):
        """The one damage range of a grade, or of the grades it runs at once."""
        for _step in grades:
            dice = [effect["dice"] for effect in effects
                    if ELEMENT_ID_TO_TOKEN.get(effect.get("effect_element")) == element]
            if len(dice) == 1:
                return _format_damage_literal(dice[0]["min"], dice[0]["max"])
            effects = grades.get(only(runs(effects, True))) or []
        return None

    def only(found):
        return next(iter(found)) if len(found) == 1 else None

    ranges = []
    for level in spell.get("levels") or []:
        first = grades.get(only(runs(level.get("effects") or [], True))) or []
        pushed = grades.get(only(runs(first, False))) or []
        ranges.append([hit(effects, row.get("element")) for effects, row in zip((first, pushed), rows)])
    if len(rows) != 2 or not ranges or any(None in level for level in ranges):
        raise SystemExit("spell %s no longer runs spell %s for its hit and its pushback hit"
                         % (ankama_id, child_id))
    for idx, row in enumerate(rows):
        row["ranges"] = [level[idx] for level in ranges]


def _rows_run_on_a_summon(spell: Mapping[str, Any], spell_lookup: Optional[Mapping[int, Mapping[str, Any]]],
                          key: str) -> List[Dict[str, Any]]:
    """The rows of the spell each rank runs on the summon RUN_ON_A_SUMMON names, rank by rank."""
    child_id, mask = RUN_ON_A_SUMMON.get(spell.get("ankama_id")) or (None, None)
    if child_id is None or not spell_lookup:
        return []
    run = [[effect["dice"]["max"] for effect in level.get("effects") or []
            if effect.get("effect_id") in CASTS_A_SPELL_EFFECT_IDS
            and (effect.get("dice") or {}).get("min") == child_id
            and effect.get("target_mask") == mask and _lands_on_cast(effect.get("triggers"))]
           for level in spell.get("levels") or []]
    child = spell_lookup.get(child_id) or {}
    grades = [level.get("grade") for level in child.get("levels") or []]
    if not run or any(len(found) != 1 or found[0] not in grades for found in run):
        raise SystemExit("spell %s no longer runs spell %s on a summon of the caster"
                         % (spell.get("ankama_id"), child_id))
    return [dict(row, situation=str(row.get("situation") or "") + "summon",
                 ranges=[row["ranges"][grades.index(grade)] for grade, in run])
            for row in (child.get("damage_templates") or {}).get(key) or []]


def _runes_triggered(spell: Mapping[str, Any], spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                     ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """(hit rows, caster buff rows), one of each per rune, of a cast triggering the runes of its caster."""
    if not spell_lookup or not _checked_quote(spell, RUNES_TRIGGERED):
        return [], []
    levels = spell.get("levels") or []
    book = str(spell.get("type_name_en") or "").replace(" Variants", "")

    def given(level):
        return {effect["value"] for effect in level.get("effects") or []
                if effect.get("effect_id") == APPLIES_STATE_EFFECT_ID and _lands_on_the_caster(effect)}

    def lands(effect, states):
        gates = [token for token in str(effect.get("target_mask") or "").split(",") if len(token) > 1]
        return _lands_on_cast(effect.get("triggers")) and all(
            token[:2] in ("*E", "*e") and (int(token[2:]) in states) == (token[1] == "E") for token in gates)

    # {rune: [(level, grade placed)]} of the spells every caster starts with
    placed: Dict[int, List[Tuple[int, int]]] = {}
    for other in spell_lookup.values():
        ranks = other.get("levels") or []
        if other.get("type_name_en") != book or not ranks or ranks[0].get("min_player_level") != 1:
            continue
        for level in ranks:
            for effect in level.get("effects") or []:
                if effect.get("effect_id") == PLACES_A_RUNE_EFFECT_ID:
                    placed.setdefault(effect["dice"]["min"], []).append(
                        (level["min_player_level"], effect["dice"]["max"]))
    hits, buffs = [], []
    for rune, grades in sorted(placed.items()):
        own = {level.get("grade"): level.get("effects") or [] for level in spell_lookup[rune]["levels"]}
        ranges, raised, element, token = [], [], set(), set()
        for level in levels:
            grade = max(place for place in grades if place[0] <= level["min_player_level"])[1]
            landing = [effect for effect in own[grade] if lands(effect, given(level))]
            hit = [effect for effect in landing if (effect.get("effect_metadata") or {}).get("category") == 2
                   and "A" in str(effect.get("target_mask")).split(",")]
            raises = [effect for effect in landing if _stat_buff_token(effect) and _lands_on_the_caster(effect)]
            if len(hit) != 1 or len(raises) != 1:
                raise SystemExit("spell %s: rune %s no longer lands one hit and one characteristic"
                                 % (spell.get("ankama_id"), rune))
            element.add(ELEMENT_ID_TO_TOKEN.get(hit[0].get("effect_element")))
            token.add(_stat_buff_token(raises[0]))
            ranges.append(SpellTransformer._format_range(hit[0].get("dice")))
            raised.append(SpellTransformer._format_range(raises[0].get("dice")))
        if len(element) != 1 or len(token) != 1:
            raise SystemExit("spell %s: rune %s changes element" % (spell.get("ankama_id"), rune))
        hits.append({"element": element.pop(), "steals": False, "heals": False, "ranges": ranges,
                     "triggers": "I", "situation": "A|"})
        name = token.pop()
        buffs.append({"token": name, "element": repr(name), "normal": raised, "critical": None, "waits": None})
    if len(hits) != len(ELEMENT_OF_A_BUFF):
        raise SystemExit("spell %s: the runes are no longer one per element" % spell.get("ankama_id"))
    return hits, buffs


def _held_hand_entry(spell: Mapping[str, Any], level_requirements: Sequence[int],
                     spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]) -> Optional[SpellEntry]:
    """The entry of a spell listed in HELD_HANDS: each hand a group named by its state, its best or worst element hits as faces."""
    if not _checked_quote(spell, HELD_HANDS):
        return None
    levels = spell.get("levels") or []

    def read(key):
        """{state: [(element or label, [range per level])]} in the order of the file."""
        hands: Dict[int, List[Tuple[str, List[str]]]] = {}
        for position, level in enumerate(levels):
            landed: Dict[int, int] = {}
            for effect in level.get(key) or []:
                metadata = effect.get("effect_metadata") or {}
                if metadata.get("category") != 2 or _client_only(effect):
                    continue
                gates = re.findall(r"\*([Ee])(\d+)", str(effect.get("target_mask") or ""))
                if len(gates) != 1 or gates[0][0] != "E" or not _lands_on_cast(effect.get("triggers")):
                    raise SystemExit("spell %s: a hit is not that of one hand" % spell.get("ankama_id"))
                state = int(gates[0][1])
                text = ((metadata.get("description") or {}).get("en") or "").lower()
                kind = (ELEMENT_ID_TO_TOKEN.get(effect.get("effect_element"))
                        or (BEST_ELEMENT_LABEL if any(word in text for word in BEST_ELEMENT_DESCRIPTION_TOKENS)
                            else WORST_ELEMENT_LABEL if any(word in text for word in WORST_ELEMENT_DESCRIPTION_TOKENS)
                            else None))
                rows = hands.setdefault(state, [])
                place = landed[state] = landed.get(state, -1) + 1
                if not position:
                    rows.append((kind, []))
                if kind is None or place >= len(rows) or rows[place][0] != kind:
                    raise SystemExit("spell %s: the hits of hand %d are not read" % (spell.get("ankama_id"), state))
                rows[place][1].append(SpellTransformer._format_range(effect.get("dice")))
        return hands

    normal, critical = read("effects"), read("critical_effects")
    if ({state: [kind for kind, _ranges in rows] for state, rows in normal.items()}
            != {state: [kind for kind, _ranges in rows] for state, rows in critical.items()}):
        raise SystemExit("spell %s: its critical hands are not its normal ones" % spell.get("ankama_id"))
    tables: Tuple[List[List[str]], List[List[str]]] = ([], [])
    elements: List[str] = []
    aggregates: List[Tuple[str, List[int]]] = []
    for state, rows in normal.items():
        for kind in dict.fromkeys(kind if kind in (BEST_ELEMENT_LABEL, WORST_ELEMENT_LABEL) else "" for kind, _ in rows):
            hits = [place for place, (own, _ranges) in enumerate(rows)
                    if (own == kind if kind else own in ELEMENT_LITERAL)]
            faces = []
            for element in WORST_ELEMENT_FACES if kind else (None,):
                faces.append([len(elements) + step for step in range(len(hits))])
                for place in hits:
                    elements.append(ELEMENT_LITERAL[element or rows[place][0]])
                    for table, hands in zip(tables, (normal, critical)):
                        table.append(list(hands[state][place][1]))
            head = "State %d%s" % (state, " - " + kind if kind else "")
            aggregates.extend((head if not position else "", face) for position, face in enumerate(faces))
    return SpellEntry(
        name=pick_name(spell),
        level_requirements=[int(level) for level in level_requirements],
        non_crit_ranges=tables[0],
        crit_ranges=tables[1],
        elements=elements,
        steals=None,
        is_linked=_convert_variant_link(spell.get("variant_link")),
        stacks=_extract_stack_limit(spell),
        aggregates=aggregates,
        order=spell.get("order") or 0,
        ankama_id=spell.get("ankama_id") or 0,
        casting=_casting(spell, len(level_requirements), spell_lookup),
        held_hand=True,
    )


def _worst_element_rows(
    spell: Mapping[str, Any],
    critical: bool,
) -> List[Dict[str, Any]]:
    """One row per element for the one hit each grade writes in the caster's worst element; [] otherwise."""
    per_level = []
    for level in spell.get("levels") or []:
        hits = []
        for effect in level.get("critical_effects" if critical else "effects") or []:
            metadata = effect.get("effect_metadata") or {}
            text = ((metadata.get("description") or {}).get("en") or "").lower()
            if (metadata.get("category") == 2
                    and not ELEMENT_ID_TO_TOKEN.get(effect.get("effect_element"))
                    and any(word in text for word in WORST_ELEMENT_DESCRIPTION_TOKENS)):
                hits.append((effect, text))
        per_level.append(hits)
    if not any(per_level) or any(len(hits) != 1 for hits in per_level):
        return []
    first, text = per_level[0][0]

    def shape(effect):
        return (effect.get("target_mask") or "", _zone_signature(effect.get("zone")),
                effect.get("triggers"), effect.get("delay") or 0)

    if (not _ungated(first.get("target_mask"))
            or any(shape(hits[0][0]) != shape(first) for hits in per_level)):
        return []
    row: Dict[str, Any] = {
        "steals": "steal" in text,
        "heals": "heal" in text,
        "ranges": [SpellTransformer._format_range(hits[0][0].get("dice"))
                   for hits in per_level],
        "triggers": first.get("triggers"),
        "situation": "%s|%s" % (first.get("target_mask") or "",
                                _zone_signature(first.get("zone"))),
    }
    if first.get("delay"):
        row["delay"] = first.get("delay")
    return [dict(row, element=element, ranges=list(row["ranges"]))
            for element in WORST_ELEMENT_FACES]


def _with_worst_element_faces(
    aggregates: Optional[List[Tuple[str, List[int]]]],
    worst_indexes: Sequence[int],
    total_row_count: int,
) -> List[Tuple[str, List[int]]]:
    """The worst-element rows as the faces of one hit, after the groups already built."""
    worst = set(worst_indexes)
    kept = [(label, list(indexes)) for label, indexes in (aggregates or [])
            if not worst & set(indexes)]
    if not aggregates and total_row_count != len(worst):
        raise SystemExit("a spell has rows beside its worst-element hit and no group to hold them")
    faces = [(WORST_ELEMENT_LABEL if position == 0 else "", [idx])
             for position, idx in enumerate(worst_indexes)]
    return kept + faces


def _poisons_through_a_portal(spell: Mapping[str, Any],
                              rows: Sequence[Mapping[str, Any]]) -> Dict[int, str]:
    """{index: token} of the poison rows only a cast through a portal lays."""
    if not PORTAL_POISONS_WAIT:
        return {}
    found = {idx: PORTAL_POISONS[row["triggers"]] for idx, row in enumerate(rows)
             if not row.get("heals") and row.get("triggers") in PORTAL_POISONS and THROUGH_A_PORTAL_MASK_LETTER
             in str(row.get("situation") or "").split("|")[0].split(",")}
    if found and PORTAL_CARD_WORDS not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s lays a poison through a portal, but its card no longer says %r"
                         % (spell.get("ankama_id"), PORTAL_CARD_WORDS))
    return found


def _listed_waits_drawn(
    aggregates: List[Tuple[str, List[int]]],
    listed: Optional[Mapping[int, str]],
) -> List[Tuple[str, List[int]]]:
    """Listed held-back rows outside every group, each in a group of its own."""
    covered = {idx for _label, indexes in aggregates for idx in indexes}
    apart = [("", [idx]) for idx in sorted(listed or {}) if idx not in covered]
    return list(aggregates) + apart if apart else aggregates


def _twins_of_another_kind_drawn(
    aggregates: List[Tuple[str, List[int]]],
    rows: Sequence[Mapping[str, Any]],
) -> List[Tuple[str, List[int]]]:
    """The heals and the steals left out of the groups for sharing the numbers of a hit, each in a group of its own."""
    def kind(idx):
        row = rows[idx]
        return (row.get("element"), bool(row.get("steals")), bool(row.get("heals")), tuple(row.get("ranges") or ()))

    covered = {idx for _label, indexes in aggregates for idx in indexes if idx < len(rows)}
    drawn, apart = {kind(idx) for idx in covered}, []
    for idx, row in enumerate(rows):
        if idx in covered or kind(idx) in drawn or not (row.get("steals") or row.get("heals")):
            continue
        drawn.add(kind(idx))
        letters = str(row.get("situation") or "").split("|")[0].split(",")
        label = "" if row.get("heals") else _state_token(row.get("state_group"))
        apart.append((PORTAL_BUFF_LABEL if THROUGH_A_PORTAL_MASK_LETTER in letters else label, [idx]))
    return list(aggregates) + apart


def _split_the_one_state_on_its_target(
    rows: Sequence[Mapping[str, Any]],
    aggregates: Sequence[Tuple[str, Sequence[int]]],
) -> Optional[List[Tuple[str, List[int]]]]:
    """States landing the same hit collapsed to one; split that hit on its target like a stateless one."""
    own = [list(indexes) for _label, indexes in aggregates
           if indexes and indexes[0] < len(rows)]
    if len(own) != 1:
        return None
    kept = own[0]
    faces = _build_target_condition_aggregates([rows[idx] for idx in kept], len(kept))
    if not faces:
        return None
    split = [(label, [kept[idx] for idx in indexes]) for label, indexes in faces]
    split.extend((label, list(indexes)) for label, indexes in aggregates
                 if not (indexes and indexes[0] < len(rows)))
    return split


def _build_best_element_aggregates(
    group_map: Mapping[Any, Sequence[int]],
    base_row_count: int,
    total_row_count: int,
) -> Optional[List[Tuple[str, List[int]]]]:
    if not group_map or total_row_count == 0:
        return None
    index_to_group: Dict[int, Any] = {}
    for group, indexes in group_map.items():
        for idx in indexes:
            index_to_group[idx] = group
    aggregates: List[Tuple[str, List[int]]] = []
    processed_groups: Set[Any] = set()
    used_indexes: Set[int] = set()
    for idx in range(base_row_count):
        group = index_to_group.get(idx)
        if group and group not in processed_groups:
            processed_groups.add(group)
            sorted_indexes = sorted(group_map[group])
            for offset, target_idx in enumerate(sorted_indexes):
                label = BEST_ELEMENT_LABEL if offset == 0 else ""
                aggregates.append((label, [target_idx]))
                used_indexes.add(target_idx)
        elif group:
            continue
        else:
            if idx not in used_indexes:
                aggregates.append(("", [idx]))
                used_indexes.add(idx)
    for idx in range(base_row_count, total_row_count):
        aggregates.append(("", [idx]))
    return aggregates


CASTER_STATE_IN_MASK = re.compile(r"\*([eE])(\d+)")


def _name_the_hit_of_a_caster_state(
    aggregates: Optional[List[Tuple[str, List[int]]]],
    groups: Mapping[Any, Sequence[int]],
    rows: Sequence[Mapping[str, Any]],
) -> Optional[List[Tuple[str, List[int]]]]:
    """Heads the best-element hit a caster in a state lands in place of the plain one with that state."""
    if not aggregates or len(groups) != 2:
        return aggregates
    asked = [{tuple(CASTER_STATE_IN_MASK.findall(str(rows[idx].get("situation") or "")))
              for idx in indexes} for indexes in groups.values()]
    if any(len(found) != 1 or len(next(iter(found))) != 1 for found in asked):
        return aggregates
    (without, state), (within, same) = [next(iter(found))[0] for found in asked]
    if (without, within) != ("e", "E") or state != same:
        return aggregates
    first = min(list(groups.values())[1])
    return [("State %s - %s" % (state, BEST_ELEMENT_LABEL) if indexes == [first] else label, indexes)
            for label, indexes in aggregates]


def _with_the_other_state_together(
    aggregates: Optional[List[Tuple[str, List[int]]]],
    rows: Sequence[Mapping[str, Any]],
) -> Optional[List[Tuple[str, List[int]]]]:
    """The rows a caster in another state lands in place of its best-element hit, as one group named after that state."""
    if not aggregates:
        return aggregates
    asked = [_state_token(row.get("state_group")) for row in rows]
    best = {asked[idx] for idx, row in enumerate(rows) if row.get("best_element_group") is not None}
    others = [idx for idx, row in enumerate(rows) if row.get("best_element_group") is None]
    named = {asked[idx] for idx in others}
    if len(best) != 1 or len(named) != 1 or "" in best | named or best == named:
        return aggregates
    kept = [(label, indexes) for label, indexes in aggregates if not set(indexes) & set(others)]
    return kept + [(named.pop(), others)]


def _block_aggregates(
    rows: Sequence[Mapping[str, Any]],
    non_crit: Sequence[Sequence[str]],
    elements: Sequence[str],
) -> Optional[List[Tuple[str, List[int]]]]:
    """Groups of one placed thing's rows, the same cases as a spell's own rows."""
    count = len(rows)
    aggregates = _build_best_element_aggregates(
        _extract_best_element_groups(rows), count, count)
    if not aggregates:
        aggregates = _build_state_aggregates(rows, count)
    if not aggregates:
        aggregates = _build_situation_aggregates(rows, count)
    if not aggregates:
        aggregates = _build_target_condition_aggregates(rows, count)
    return _collapse_identical_aggregates(aggregates, elements, non_crit)


def _append_placed_blocks(
    blocks: Sequence[Mapping[str, Any]],
    level_count: int,
    base_row_count: int,
    non_crit: List[List[str]],
    crit: Optional[List[List[str]]],
    elements: List[str],
    steals: Optional[List[bool]],
    heals: Optional[List[bool]],
    aggregates: Optional[Sequence[Tuple[str, List[int]]]],
) -> Tuple[Optional[List[List[str]]], Optional[List[bool]], Optional[List[bool]],
           List[Tuple[str, List[int]]], Dict[int, str], Dict[int, str]]:
    """The placed things' rows after the spell's own, each block a labelled group."""
    own_count = len(non_crit)
    groups: List[Tuple[str, List[int]]] = [
        (label, list(indexes)) for label, indexes in (aggregates or [])]
    if not groups and own_count:
        # The own rows stay one group, buff rows one each, as the other builders do
        if base_row_count:
            groups.append(("", list(range(base_row_count))))
        groups.extend(("", [idx]) for idx in range(base_row_count, own_count))
    waits: Dict[int, str] = {}
    lands: Dict[int, str] = {}
    for block in blocks:
        rows = block.get("normal") or []
        if not rows:
            continue
        start = len(non_crit)
        block_non_crit = [_fit_ranges(list(row.get("ranges", [])), level_count)
                          for row in rows]
        block_crit = [_fit_ranges(list(row.get("ranges", [])), level_count)
                      for row in (block.get("critical") or [])]
        block_elements = [ELEMENT_LITERAL.get(row.get("element"), repr(row.get("element")))
                          for row in rows]
        if block_crit or crit is not None:
            if crit is None:
                crit = [list(ranges) for ranges in non_crit]
            for idx, ranges in enumerate(block_non_crit):
                crit.append(list(block_crit[idx]) if idx < len(block_crit)
                            else list(ranges))
        non_crit.extend(block_non_crit)
        elements.extend(block_elements)
        block_steals = [bool(row.get("steals")) for row in rows]
        block_heals = [bool(row.get("heals")) for row in rows]
        if steals is not None or any(block_steals):
            steals = (steals if steals is not None else [False] * start) + block_steals
        if heals is not None or any(block_heals):
            heals = (heals if heals is not None else [False] * start) + block_heals
        label = PLACED_LABELS[block["kind"]][1 if all(block_heals) else 0]
        block_groups = _block_aggregates(rows, block_non_crit, block_elements)
        if block_groups:
            shifted = [(name, [start + idx for idx in indexes])
                       for name, indexes in block_groups]
            first, indexes = shifted[0]
        else:
            shifted = [("", list(range(start, start + len(rows))))]
            first, indexes = shifted[0]
        # The head names the gating state unless the first group has a name
        if not first and block.get("waits") == "state":
            first = _state_token(block.get("state_group"))
        shifted[0] = (first, indexes)
        for position, (name, indexes) in enumerate(shifted):
            if name:
                name = "%s - %s" % (label, name)
            elif not position:
                name = label
            groups.append((name, indexes))
        for idx in range(start, start + len(rows)):
            if block.get("waits"):
                waits[idx] = block["waits"]
            elif block.get("lands"):
                lands[idx] = block["lands"]
    return crit, steals, heals, groups, waits, lands


def _own_ap_cost_rows(spell: Mapping[str, Any]) -> List[List[Mapping[str, Any]]]:
    """Per level, the rows raising the spell's own AP cost."""
    return [[effect for key in ("effects", "critical_effects") for effect in level.get(key) or []
             if effect.get("effect_id") == RAISES_ITS_AP_COST_EFFECT_ID
             and (effect.get("dice") or {}).get("min") == spell.get("ankama_id")]
            for level in spell.get("levels") or []]


def _unlisted_ap_cost_growth(spell: Mapping[str, Any]) -> Optional[str]:
    """Why an unlisted spell whose casts raise its own AP cost misreads."""
    if spell.get("ankama_id") in AP_COST_GROWS or not any(_own_ap_cost_rows(spell)):
        return None
    return "its casts raise its own AP cost, which no table lists"


def _ap_cost_growth(spell: Mapping[str, Any]) -> Optional[Tuple[List[int], List[int]]]:
    """(AP each cast adds to the later casts of its turn, casts that add it) per level of a listed spell."""
    ankama_id = spell.get("ankama_id")
    levels = spell.get("levels") or []
    rows = _own_ap_cost_rows(spell)
    quote = AP_COST_GROWS.get(ankama_id)
    if quote is None:
        return None
    if quote.lower() not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; its casts were made to raise its AP "
                         "cost on that sentence" % (ankama_id, quote))
    steps: List[int] = []
    caps: List[int] = []
    for level, own in zip(levels, rows):
        values = {row.get("value") for row in own}
        cap = level.get("max_stack")
        if (len(own) != 2 or len(values) != 1 or not isinstance(min(values), int)
                or min(values) <= 0 or not isinstance(cap, int) or cap < 1
                or level.get("max_cast_per_turn") == 1
                or any(row.get("duration") != 1 or row.get("delay") or row.get("random")
                       or row.get("target_mask") != "C" or row.get("triggers") != "I"
                       or _client_only(row) for row in own)):
            raise SystemExit("spell %s: its rows no longer raise its AP cost for the rest "
                             "of its turn" % ankama_id)
        steps.append(min(values))
        caps.append(cap)
    if not steps:
        raise SystemExit("spell %s: it has no level raising its AP cost" % ankama_id)
    return steps, caps


def _caster_ap_rows(level: Mapping[str, Any], spell_lookup: Mapping[int, Mapping[str, Any]]
                    ) -> List[Tuple[Mapping[str, Any], int]]:
    """[(AP row, casts whose gain stands at once, 0 for no limit)] a level lands on its caster on cast, through the spells it casts on the caster."""
    out = []
    for effect in level.get("effects") or []:
        if (effect.get("effect_id") not in CASTS_A_SPELL_EFFECT_IDS
                or str(effect.get("target_mask") or "") != "C" or effect.get("triggers") != "I"
                or effect.get("delay") or effect.get("random") or _client_only(effect)):
            continue
        dice = effect.get("dice") or {}
        for child_level in (spell_lookup.get(dice.get("min")) or {}).get("levels") or []:
            if child_level.get("grade") != dice.get("max"):
                continue
            for row in child_level.get("effects") or []:
                letters = {token for token in str(row.get("target_mask") or "").split(",")
                           if token and not token.startswith("*")}
                if (row.get("effect_id") == GIVES_AP_EFFECT_ID and letters == {"C"}
                        and row.get("triggers") == "I" and not row.get("delay")
                        and not row.get("random") and not _client_only(row)):
                    out.append((row, max(0, int(child_level.get("max_stack") or 0))))
    return out


def _ap_gain(spell: Mapping[str, Any], spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
             ) -> Optional[Tuple[List[int], List[int]]]:
    """(AP each cast gives back to its caster at once, casts whose gain stands at once) per level of a listed spell."""
    ankama_id = spell.get("ankama_id")
    quote = AP_GAIN_FROM_THE_CARD.get(ankama_id)
    if quote is None:
        return None
    if quote not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; its casts were made to give the caster AP "
                         "on that sentence" % (ankama_id, quote))
    gains = []
    stacks = []
    for level in spell.get("levels") or []:
        rows = _caster_ap_rows(level, spell_lookup or {})
        values = [(row.get("dice") or {}).get("min") for row, _stack in rows]
        if (len(rows) != 1 or not isinstance(values[0], int) or values[0] <= 0
                or values[0] >= int(level.get("ap_cost") or 0)
                or not (rows[0][0].get("duration") or 0) >= 1):
            raise SystemExit("spell %s: its rows no longer give its caster AP on cast" % ankama_id)
        gains.append(values[0])
        stacks.append(rows[0][1])
    if not gains:
        raise SystemExit("spell %s: it has no level giving its caster AP" % ankama_id)
    return gains, stacks


def _casting(spell: Mapping[str, Any], level_count: int,
             spell_lookup: Optional[Mapping[int, Mapping[str, Any]]] = None
             ) -> Optional[Dict[str, List[int]]]:
    """Cost and cast limits per level; 0 means no limit."""
    levels = spell.get("levels") or []
    if len(levels) != level_count:
        return None
    ap_costs = [level.get("ap_cost") for level in levels]
    if any(cost is None for cost in ap_costs):
        return None
    casting: Dict[str, List[int]] = {"ap": [int(cost) for cost in ap_costs]}
    for key, field in (("per_turn", "max_cast_per_turn"),
                       ("per_target", "max_cast_per_target"),
                       ("cooldown", "min_cast_interval")):
        values = [int(level.get(field) or 0) for level in levels]
        if any(values):
            casting[key] = values
    # Crit chance in percent, 0 means the spell cannot crit
    crit = [int(level.get("critical_hit_probability") or 0) for level in levels]
    if any(crit):
        casting["crit"] = crit
    growth = _ap_cost_growth(spell)
    if growth:
        casting["ap_growth"], casting["ap_growth_cap"] = growth
    gain = _ap_gain(spell, spell_lookup)
    if gain:
        casting["ap_gain"], stacks = gain
        if any(stacks):
            casting["ap_gain_stack"] = stacks
    return casting


def _checked_quote(spell: Mapping[str, Any], listed: Mapping[int, str]) -> bool:
    """Whether the spell is listed, its card still saying the words it was listed on."""
    quote = listed.get(spell.get("ankama_id"))
    if quote is None:
        return False
    if quote.lower() not in str(spell.get("description_fr") or "").lower():
        raise SystemExit("spell %s no longer says %r; its rows were read on that sentence"
                         % (spell.get("ankama_id"), quote))
    return True


def _rows_one_enemy_takes(spell: Mapping[str, Any], rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The damage rows without the previews no hit stands behind and the copies on another zone."""
    if spell.get("ankama_id") in NO_HIT_PREVIEWS:
        kept = [row for row in rows
                if not NO_SUCH_MONSTER_MASK.search(str(row.get("situation") or "").split("|")[0])]
        if rows and len(kept) == len(rows):
            raise SystemExit("spell %s: none of its rows is a preview" % spell.get("ankama_id"))
        rows = kept
    if spell.get("ankama_id") in STEALS_OF_A_SUMMON:
        kept = [row for row in rows
                if not SUMMON_ALONE_MASK.search(str(row.get("situation") or "").split("|")[0])]
        if rows and len(kept) == len(rows):
            raise SystemExit("spell %s: none of its rows is a summon's" % spell.get("ankama_id"))
        rows = kept
    if not rows or not _checked_quote(spell, ONE_HIT_IN_TWO_ZONES):
        return rows
    seen, kept = set(), []
    for row in rows:
        mask = str(row.get("situation") or "").split("|")[0]
        hit = (mask, row.get("element"), row.get("triggers"), bool(row.get("steals")),
               bool(row.get("heals")), tuple(row.get("ranges") or ()))
        if hit not in seen:
            kept.append(row)
        seen.add(hit)
    if len(rows) != 2 * len(kept):
        raise SystemExit("spell %s: its rows are no longer one per zone" % spell.get("ankama_id"))
    return kept


def _poison_with_its_hit(rows: Sequence[Mapping[str, Any]], aggregates):
    """The groups whose mask needs the same states as one, the first cast finding no poison."""
    merged: Dict[Any, List[int]] = {}
    for _label, indices in aggregates:
        row = rows[indices[0]] if indices[0] < len(rows) else None
        key = tuple(sorted(_gate_states(row.get("state_group"))[0])) if row else ("", indices[0])
        merged.setdefault(key, []).extend(indices)
    return [("", sorted(indices)) for indices in merged.values()]


def _planted_hit(spell: Mapping[str, Any], level_count: int, spell_lookup
                 ) -> Optional[Tuple[str, List[str], Dict[str, Any]]]:
    """(element, range per level, counter) of the hit the cast sets off where an earlier one planted, or None."""
    for child_id, state in PLANTED_ON_THE_TARGET.items():
        if spell.get("ankama_id") == child_id:
            continue
        wanted = "E%d" % state
        runs = [[str(effect.get("target_mask") or "").split(",") for effect in level.get("effects") or []
                 if effect.get("effect_id") in CASTS_A_SPELL_EFFECT_IDS and not _client_only(effect)
                 and _lands_on_cast(effect.get("triggers"))
                 and (effect.get("dice") or {}).get("min") == child_id]
                for level in (spell.get("levels") or [])[:level_count]]
        on_enemies = [[mask for mask in masks if "A" in mask] for masks in runs]
        if not any(on_enemies):
            continue
        child = spell_lookup.get(child_id) or {}
        hits = [effect for level in child.get("levels") or [] for effect in level.get("effects") or []
                if not _client_only(effect) and effect.get("effect_element") in ELEMENT_ID_TO_TOKEN
                and (effect.get("effect_metadata") or {}).get("category") == 2]
        if not all(on_enemies) or [hit.get("target_mask") for hit in hits] != ["A," + wanted]:
            raise SystemExit("spell %s: the hit %s leaves with is no longer read"
                             % (spell.get("ankama_id"), child_id))
        # The steps read the value one after the other: 0 goes to 2, then to 1, and 1 to 0
        takes, plants = [(-1, (("=", 1),))], [(2, (("=", 0),)), (-1, (("=", 1),)), (-1, (("=", 2),))]
        only_takes = all(wanted in mask for masks in on_enemies for mask in masks)
        return (ELEMENT_ID_TO_TOKEN[hits[0]["effect_element"]],
                [SpellTransformer._format_range(hits[0].get("dice"))] * level_count,
                {"id": child_id, "start": 0, "moves": [takes if only_takes else plants] * level_count})
    return None


def _carry_states(spell: Mapping[str, Any]) -> Optional[Dict[str, List[List[int]]]]:
    """What each level asks and moves of the fighter carried and of the drunk state."""
    try:
        from .generate_defense_spells import criterion_states
    except ImportError:
        from generate_defense_spells import criterion_states
    states: Dict[str, List[List[int]]] = {key: [] for key in ("needs", "forbids", "gives", "takes")}
    for level in spell.get("levels") or []:
        effects = level.get("effects") or []
        ids = {effect.get("effect_id") for effect in effects}
        put_on = {effect.get("value") for effect in effects if effect.get("effect_id") == APPLIES_STATE_EFFECT_ID
                  and {"C", "c"} & set(_mask_tokens(effect)) and not effect.get("delay")}
        asked = [needs for needs, _barred in criterion_states(level.get("states_criterion")) or []]
        picks_up = CARRIES_EFFECT_ID in ids and any(SOBER in needs for needs in asked)
        throws = THROWS_EFFECT_ID in ids and asked == [{CARRIER}]
        states["needs"].append([CARRIER] if throws else [DRUNK] if asked == [{DRUNK}] else [])
        states["forbids"].append([CARRIER, DRUNK] if picks_up else [])
        states["gives"].append([CARRIER] if picks_up else [DRUNK] if DRUNK in put_on else [])
        states["takes"].append([CARRIER] if throws else [DRUNK] if SOBER in put_on else [])
    return {key: found for key, found in states.items() if any(found)} or None


def build_state_casts_map(class_data: Mapping[str, Any], all_spells: Sequence[Mapping[str, Any]],
                          known_by_class: Mapping[str, Set[Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """{class: the spells outside DAMAGE_SPELLS that pick up the fighter a throw asks for}."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    for class_name, book in _class_books(class_data).items() if CARRY_READ else ():
        for spell in all_spells:
            states = _carry_states(spell) if spell.get("ankama_id") in book else None
            if not states or spell["ankama_id"] in known_by_class.get(class_name, ()) or not any(
                    CARRIER in given for given in states.get("gives") or []):
                continue
            levels = [int(level) for level in spell.get("level_requirements") or []]
            out.setdefault(class_name, []).append({
                "spell_id": spell["ankama_id"], "name": spell["name_en"], "levels": levels,
                "casting": _casting(spell, len(levels)), "caster_states": states})
    return out


def _states_swapped_by(helper: Mapping[str, Any]) -> List[int]:
    """The caster states a helper spell swaps: its first grade only runs its other grades, one per state."""
    grades = helper.get("levels") or []
    states = []
    for effect in (grades[0].get("effects") or []) if len(grades) > 1 else []:
        held = CASTER_IN_A_STATE.match(str(effect.get("target_mask") or ""))
        if (effect.get("effect_id") != RUNS_A_SPELL_EFFECT_ID or not held
                or (effect.get("dice") or {}).get("min") != helper.get("ankama_id")):
            return []
        grade = grades[int(effect["dice"]["max"]) - 1]
        if not any(row.get("effect_id") == SPELL_COOLDOWN_EFFECT_ID for row in grade.get("effects") or []):
            return []
        states.append(int(held.group(1)))
    return sorted(states)


def _state_swapped_in(level: Mapping[str, Any],
                      spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                      ) -> Tuple[List[int], List[int]]:
    """(the mask state a level puts on, the ones it swaps between), both empty for a cast that puts on none."""
    effects = level.get("effects") or []
    swapped: List[int] = []
    for effect in effects:
        if effect.get("effect_id") == RUNS_A_SPELL_ON_THE_CASTER_EFFECT_ID:
            helper = (spell_lookup or {}).get((effect.get("dice") or {}).get("min"))
            swapped = swapped or _states_swapped_by(helper or {})
    given = [effect["value"] for effect in effects
             if effect.get("effect_id") == APPLIES_STATE_EFFECT_ID and effect.get("value") in swapped]
    return given, swapped if given else []


def _mask_states(spell: Mapping[str, Any],
                 spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                 ) -> Optional[Dict[str, List[List[int]]]]:
    """The mask states each level is cast in, and the one a mask puts on in place of the others."""
    try:
        from .generate_defense_spells import criterion_states
    except ImportError:
        from generate_defense_spells import criterion_states
    states: Dict[str, List[List[int]]] = {"needs": [], "forbids": [], "gives": [], "takes": []}
    for level in spell.get("levels") or []:
        given, swapped = _state_swapped_in(level, spell_lookup)
        opened_by = {state for state in MASK_STATES
                     if any(needs & MASK_STATES <= {state} and state not in forbids
                            for needs, forbids in criterion_states(level.get("states_criterion")) or [])}
        # No part of the criterion reads a mask, or it is no state test
        if given or not opened_by:
            opened_by = set(MASK_STATES)
        states["needs"].append(sorted(opened_by) if len(opened_by) == 1 else [])
        states["forbids"].append([MASK_CAST_THIS_TURN] if given else sorted(MASK_STATES - opened_by))
        states["gives"].append(given and given + [MASK_CAST_THIS_TURN])
        states["takes"].append([state for state in swapped if state not in given])
    return {key: rows for key, rows in states.items() if any(rows)} or None


def _states_barring_the_next_casts(spell: Mapping[str, Any]) -> Optional[Dict[str, List[List[int]]]]:
    """The caster state each level is barred by and puts on at once, so one such cast a turn."""
    states: List[List[int]] = []
    for level in spell.get("levels") or []:
        barred = BARRED_BY_A_STATE.match(str(level.get("states_criterion") or ""))
        state = int(barred.group(1)) if barred else None
        states.append([state] if state is not None and any(
            effect.get("effect_id") == APPLIES_STATE_EFFECT_ID and effect.get("value") == state
            and _lands_on_the_caster(effect) and _lands_on_cast(effect.get("triggers"))
            and not effect.get("delay")
            for effect in level.get("effects") or []) else [])
    return {"forbids": states, "gives": [list(row) for row in states]} if any(states) else None


def convert_spell(
    spell: Mapping[str, Any],
    *,
    spell_lookup: Optional[Mapping[int, Mapping[str, Any]]] = None,
) -> Optional[SpellEntry]:
    damage = spell.get("damage_templates") or {}
    level_requirements = spell.get("level_requirements") or damage.get("levels")
    if not level_requirements:
        return None
    held = _held_hand_entry(spell, level_requirements, spell_lookup)
    if held:
        return held
    level_count = len(level_requirements)
    mp_stack_spec = _prepare_mp_stackable_damage(spell, damage, level_count)
    if not damage.get("stackable_damage"):
        _prepare_base_damage_stackable_damage(spell, damage, level_count)
    _recast_caps_from_max_stack(spell, damage, level_count, spell_lookup)
    _boost_from_a_card_drawn(spell, damage, level_count, spell_lookup)
    _boosts_for_the_rest_of_the_turn(spell, damage, level_count)
    boost, boost_problem = _boost_after_a_skipped_turn(spell, damage, level_count)
    if boost:
        damage["stackable_damage"] = None
    boost_problem = _one_boost_for_the_next_casts(spell, damage, level_count) or boost_problem
    later_boosts, later_problem = _boosts_on_a_later_cast(spell, damage, level_count)
    boost_problem = boost_problem or later_problem
    boost_problem = (_one_stack_from_its_own_state(spell, damage, level_count)
                     or _unlisted_ap_cost_growth(spell) or boost_problem)
    state_boost = _boost_from_a_target_state(spell, damage, level_count, spell_lookup)
    if state_boost:
        damage["stackable_damage"] = None
    stack_limit = _extract_stack_limit(spell)
    each_hit = _stack_limit_of_a_buff_cast_on_each_hit(spell, spell_lookup)
    if each_hit:
        stack_limit = max(stack_limit or 0, each_hit)

    normal_rows = _rows_one_enemy_takes(spell, damage.get("normal") or [])
    crit_rows = _rows_one_enemy_takes(spell, damage.get("critical") or [])
    runes, rune_buffs = _runes_triggered(spell, spell_lookup)
    normal_rows = normal_rows or runes
    normal_rows = normal_rows + _rows_run_on_a_summon(spell, spell_lookup, "normal")
    crit_rows = crit_rows + _rows_run_on_a_summon(spell, spell_lookup, "critical")
    _give_the_rows_of_the_spell_run(spell, normal_rows, spell_lookup, critical=False)
    _give_the_rows_of_the_spell_run(spell, crit_rows, spell_lookup, critical=True)
    # Before the stack rows are cloned from them
    delay_problem = _stamp_delays(spell, normal_rows, critical=False)
    delay_problem = _stamp_delays(spell, crit_rows, critical=True) or delay_problem

    stack_row_block = len(normal_rows)
    stack_labels: Optional[List[str]] = None
    if damage.get("stackable_damage") and len(normal_rows) > 1:
        stack_labels, stack_cap = _expand_multi_row_stackable_damage(
            normal_rows,
            crit_rows,
            damage.get("stackable_damage") or {},
            level_count,
            stack_limit,
        )
        if stack_labels:
            damage["stackable_damage"] = None
            if stack_cap:
                stack_limit = max(stack_limit or 0, stack_cap)
        stack_row_block = stack_row_block or len(normal_rows)
        if stack_labels and _checked_quote(spell, CAST_FROM_ITS_FIRST_STACK):
            crit_block = len(crit_rows) // len(stack_labels)
            normal_rows, crit_rows = normal_rows[stack_row_block:], crit_rows[crit_block:]
            stack_labels = stack_labels[1:]

    copies: List[Tuple[str, Sequence[int]]] = list(later_boosts)
    if boost:
        copies.insert(0, (CAST_TWO_TURNS_LATER, boost))
    if state_boost:
        copies.append((ON_A_TELEFRAG_TARGET, state_boost))
    boosted: Dict[int, str] = {}
    if copies:
        if len(crit_rows) not in (0, len(normal_rows)):
            raise SystemExit("spell %s: its critical rows no longer match its rows"
                             % spell.get("ankama_id"))
        base = len(normal_rows)
        for position, (trigger, _per_grade) in enumerate(copies, 1):
            boosted.update(dict.fromkeys(range(position * base, (position + 1) * base), trigger))
        for table in (normal_rows, crit_rows):
            originals = list(table)
            for _trigger, per_grade in copies:
                table.extend([_boosted_copy(row, per_grade) for row in originals])

    worst_rows = _worst_element_rows(spell, critical=False)
    worst_crit = _worst_element_rows(spell, critical=True) if worst_rows else []
    worst_indexes: List[int] = []
    if worst_rows and len(worst_crit) == len(worst_rows):
        worst_indexes = list(range(len(normal_rows), len(normal_rows) + len(worst_rows)))
        normal_rows = list(normal_rows) + worst_rows
        crit_rows = list(crit_rows) + worst_crit if (crit_rows or worst_crit) else []

    best_element_groups = _extract_best_element_groups(normal_rows)
    drawn_runs, draw_problem = _drawn_runs(spell, normal_rows, crit_rows)
    base_row_count = len(normal_rows)
    _waiting_rows = _rows_that_wait(normal_rows)
    # Crit rows can differ from normal ones (Sentence: 3 vs 4 rows)
    _waiting_crit = _rows_that_wait(crit_rows) if crit_rows else None
    portal_poisons = _poisons_through_a_portal(spell, normal_rows)

    non_crit: List[List[str]] = [
        [str(value) for value in row.get("ranges", [])]
        for row in normal_rows
    ]
    crit: Optional[List[List[str]]] = (
        [[str(value) for value in row.get("ranges", [])] for row in crit_rows]
        if crit_rows
        else None
    )
    elements: List[str] = [
        ELEMENT_LITERAL.get(row.get("element"), repr(row.get("element")))
        for row in normal_rows
    ]
    steals_raw = [bool(row.get("steals")) for row in normal_rows]
    steals = steals_raw if any(steals_raw) else None
    heals_raw = [bool(row.get("heals")) for row in normal_rows]
    heals = heals_raw if any(heals_raw) else None

    buff_rows = _extract_stat_buff_rows(spell, len(level_requirements), spell_lookup) + rune_buffs
    waiting_buffs: Dict[int, str] = {}
    buff_problem = None
    buff_indexes: List[Tuple[int, Mapping[str, Any]]] = []
    held_as, held_quote = HELD_BUFFS.get(spell.get("ankama_id")) or (None, None)
    if held_as and buff_rows and _checked_quote(spell, {spell.get("ankama_id"): held_quote}):
        buff_rows = [{**row, "waits": row["waits"] or held_as} for row in buff_rows]
    if buff_rows:
        for row in buff_rows:
            buff_indexes.append((len(non_crit), row))
            if row["waits"] == "":
                buff_problem = "its %s row waits on a trigger no token reads" % row["token"]
            elif row["waits"]:
                waiting_buffs[len(non_crit)] = row["waits"]
            non_crit.append(row["normal"])
            if row["critical"] is not None and len(row["critical"]) == len(level_requirements):
                if crit is None:
                    crit = []
                crit.append(row["critical"])
            elif crit is not None:
                crit.append(list(row["normal"]))
            elements.append(row["element"])
        if steals is not None:
            steals.extend([False] * len(buff_rows))
        if heals is not None:
            heals.extend([False] * len(buff_rows))
    stack_aggregates = _apply_stackable_damage(
        damage,
        level_requirements,
        non_crit,
        crit,
        elements,
        steals,
        heals,
        _counts_its_own_target(spell, spell_lookup),
        _declared_stack_limit(spell)[0],
    )
    if stack_aggregates and mp_stack_spec and mp_stack_spec.get("labels"):
        stack_aggregates = _apply_custom_stack_labels(stack_aggregates, mp_stack_spec["labels"])
    best_element_aggregates = _build_best_element_aggregates(
        best_element_groups,
        base_row_count,
        len(non_crit),
    )
    best_element_aggregates = _with_the_other_state_together(best_element_aggregates, normal_rows)
    best_element_aggregates = _name_the_hit_of_a_caster_state(
        best_element_aggregates, best_element_groups, normal_rows)
    aggregates = best_element_aggregates or stack_aggregates
    aggregates_from_best = aggregates is best_element_aggregates and aggregates is not None
    if worst_indexes:
        aggregates = _with_worst_element_faces(aggregates, worst_indexes, len(non_crit))
    if not aggregates and stack_labels and stack_row_block:
        aggregates = _build_stack_row_aggregates(
            stack_row_block, base_row_count, stack_labels,
            together=_stack_rows_land_together(spell, normal_rows[:stack_row_block]))
    if aggregates_from_best and aggregates and stack_labels and stack_row_block:
        aggregates = _prefix_stack_labels(aggregates, stack_row_block, stack_labels)
    if not aggregates:
        aggregates = _build_drawn_aggregates(drawn_runs, len(normal_rows), len(non_crit),
                                             [row.get("element") for row in normal_rows])
        if aggregates and buff_rows and drawn_runs:
            aggregates = _pair_buffs_with_their_draw(
                aggregates, drawn_runs, _drawn_groups(spell, normal_rows, critical=False) or {},
                buff_rows, base_row_count)
    drawn_hits = _drawn_hits(spell, normal_rows, crit_rows, spell_lookup)
    if not aggregates and drawn_hits:
        aggregates = [(DRAWN_HAND_LABEL, list(range(len(normal_rows))))]
    if not aggregates:
        aggregates = _build_one_element_aggregates(
            spell, normal_rows, crit_rows, len(non_crit), buff_rows)
    state_aggregates = None
    if not aggregates:
        state_aggregates = _build_state_aggregates(normal_rows, len(non_crit))
        aggregates = state_aggregates
        if aggregates and _checked_quote(spell, HIT_AND_POISON_OF_ONE_CAST):
            aggregates = state_aggregates = _poison_with_its_hit(normal_rows, aggregates)
    thrown_aggregates = None
    if not aggregates:
        thrown_aggregates = _build_thrown_hit_aggregates(
            normal_rows, crit_rows, len(non_crit))
        aggregates = thrown_aggregates
    if not aggregates:
        aggregates = _build_situation_aggregates(normal_rows, len(non_crit))
    if not aggregates:
        aggregates = _build_duplicated_row_aggregates(
            spell.get("ankama_id"), normal_rows, len(non_crit))
    if not aggregates:
        aggregates = _build_counter_branch_aggregates(spell, normal_rows, len(non_crit))
    if not aggregates:
        aggregates = _build_previewed_counter_aggregates(
            spell, normal_rows, len(non_crit), spell_lookup)
    if not aggregates:
        aggregates = _build_target_condition_aggregates(normal_rows, len(non_crit))
    if not aggregates:
        aggregates = _build_summon_target_aggregates(normal_rows, len(non_crit))
    # A throw's heal and hit share their numbers, the collapse would keep the heal only
    collapsed = (thrown_aggregates if thrown_aggregates
                 else _collapse_identical_aggregates(aggregates, elements, non_crit))
    # Name the states only when nothing collapsed
    if (state_aggregates is not None and collapsed is not None
            and len(collapsed) == len(state_aggregates)):
        collapsed = _label_state_aggregates(normal_rows, collapsed)
    elif state_aggregates is not None and collapsed is not None:
        collapsed = _split_the_one_state_on_its_target(normal_rows, collapsed) or collapsed
    gates = _row_counter_gates(spell, normal_rows, spell_lookup)
    read_at = _counter_from_the_card(spell, gates)
    aggregates = _label_counter_groups(collapsed, gates, spell_lookup, read_at)
    if boost:
        # A heal and a hit sharing their numbers are still two rows, and so are their boosted copies
        aggregates = [("", [index]) for index in range(len(normal_rows))]
    placed_blocks = damage.get("placed") or []
    block_waits: Dict[int, str] = {}
    block_lands: Dict[int, str] = {}
    if placed_blocks:
        crit, steals, heals, aggregates, block_waits, block_lands = _append_placed_blocks(
            placed_blocks, level_count, base_row_count, non_crit, crit,
            elements, steals, heals, aggregates)
    if aggregates:
        aggregates = _listed_waits_drawn(aggregates, CONDITIONAL_ROWS.get(spell.get("ankama_id")))
        if TWINS_OF_ANOTHER_KIND_DRAWN:
            aggregates = _twins_of_another_kind_drawn(aggregates, normal_rows)
        covered = {idx for _label, indexes in aggregates for idx in indexes}
        aggregates = list(aggregates) + [(PORTAL_BUFF_LABEL, [idx]) for idx in portal_poisons if idx not in covered]
    if not non_crit and not _hits_enemies_with_a_hp_share(spell):
        return None
    counter_problem = None
    try:
        counter = _turn_counter(spell, gates, buff_indexes, level_count, spell_lookup, read_at,
                                [(elements[index], non_crit[index],
                                  crit[index] if crit and index < len(crit) else None)
                                 for index in range(len(non_crit))])
    except SystemExit as problem:
        counter, counter_problem = None, str(problem)
    holds_back = dict(_waiting_rows[1])
    holds_back.update(block_waits)
    holds_back.update(boosted)
    holds_back.update(portal_poisons)
    for idx, trigger in _rows_only_on_allies(normal_rows, crit_rows).items():
        holds_back.setdefault(idx, trigger)
    _check_hand_held_ally_rows(spell.get("ankama_id"), normal_rows, CONDITIONAL_ROWS.get(spell.get("ankama_id")))
    planted = _planted_hit(spell, level_count, spell_lookup)
    if planted:
        if counter or counter_problem or steals or heals or len(aggregates or [0]) != 1:
            raise SystemExit("spell %s: the hit of what it planted has no place among its rows"
                             % spell.get("ankama_id"))
        element, ranges, counter = planted
        counter["faces"] = [((("=", 1),), [len(non_crit)])]
        aggregates = [(label, list(indexes) + [len(non_crit)]) for label, indexes in aggregates or []]
        for table in (non_crit, crit or []):
            table.append(list(ranges))
        elements.append(ELEMENT_LITERAL[element])
    conditional = _conditional_rows(spell.get("ankama_id") or 0, elements, holds_back)
    when = DELAYED_WHEN.get(spell.get("ankama_id"), LATER_TURN)
    listed_late = _delayed_rows(spell.get("ankama_id") or 0, normal_rows, crit_rows)
    late = _late_rows(normal_rows, {**_waiting_rows[0], **listed_late}, when,
                      conditional or {})
    late = {idx: turn for idx, turn in late.items() if idx not in portal_poisons}
    delayed = dict(late)
    delayed.update(block_lands)
    delayed_crit = None
    if _waiting_crit is not None:
        late_crit = _late_rows(crit_rows, {**_waiting_crit[0], **listed_late}, when,
                               conditional or {})
        late_crit = {idx: turn for idx, turn in late_crit.items() if idx not in portal_poisons}
        if late_crit != late:
            delayed_crit = dict(late_crit)
            delayed_crit.update(block_lands)
    trigger_problem = (
        buff_problem
        or _unread_trigger(normal_rows, conditional or {}, delayed)
        or _unread_trigger(crit_rows, conditional or {},
                           delayed if delayed_crit is None else delayed_crit))
    aggregates = _label_the_recast_ladder(spell, aggregates, conditional)
    aggregates = _label_the_portal_buffs(spell, aggregates, elements, non_crit)
    stacks = stack_limit
    variant_link = spell.get("variant_link")
    is_linked = _convert_variant_link(variant_link)

    name = pick_name(spell)
    order = spell.get("order") or 0
    ankama_id = spell.get("ankama_id") or 0
    entry = SpellEntry(
        name=name,
        level_requirements=[int(level) for level in level_requirements],
        non_crit_ranges=non_crit,
        crit_ranges=crit,
        elements=elements,
        steals=steals,
        heals=heals,
        is_linked=is_linked,
        stacks=stacks,
        aggregates=aggregates,
        order=order,
        ankama_id=ankama_id,
        casting=_casting(spell, len(level_requirements), spell_lookup),
        conditional=conditional,
        delayed=delayed or None,
        delayed_crit=delayed_crit,
        waiting_buffs=waiting_buffs or None,
        draw_problem=draw_problem,
        delay_problem=delay_problem,
        trigger_problem=trigger_problem,
        boost_problem=boost_problem,
        stacks_on_recast=_stacks_on_recast(spell, aggregates, conditional, delayed,
                                           normal_rows),
        counter=counter,
        counter_problem=counter_problem,
        caster_states=(_states_barring_the_next_casts(spell)
                       or (_mask_states(spell, spell_lookup) if MASK_STATES else None)
                       or (_carry_states(spell) if CARRY_READ else None)),
        drawn_hits=drawn_hits,
    )
    entry.recast_needs_prey = (entry.stacks_on_recast
                               and PREY_ONLY_GROWTH in RECAST_STACKS[ankama_id].lower())

    _attach_special_buff_scaling(spell, entry, spell_lookup=spell_lookup)
    return entry


def _attach_special_buff_scaling(
    spell: Mapping[str, Any],
    entry: SpellEntry,
    *,
    spell_lookup: Optional[Mapping[int, Mapping[str, Any]]] = None,
) -> None:
    scaling = _sacrifice_scaling(spell, spell_lookup)
    if not scaling:
        scaling = _mp_buff_scaling(spell, spell_lookup)
    if not scaling:
        scaling = _hit_buff_scaling(spell)
    if not scaling:
        return
    entry.buff_scaling = scaling
    desired_stacks = scaling.get("selection_count", 0)
    if desired_stacks <= 0:
        desired_stacks = scaling.get("max_effective", 0)
    if desired_stacks and (entry.stacks is None or desired_stacks > entry.stacks):
        entry.stacks = desired_stacks


def _final_raises(level, spell_lookup, by_a_summon=False, seen=frozenset()):
    """{buff_final or buff_finalheals: {whether a summon of the caster is asked: percents}} one cast lands on it at once."""
    found: Dict[str, Dict[bool, Set[int]]] = {}
    for effect in level.get("effects") or []:
        if (_client_only(effect) or not _lands_on_cast(effect.get("triggers")) or effect.get("delay")
                or effect.get("random")):
            continue
        dice = effect.get("dice") or {}
        token = _stat_buff_token(effect)
        if token in FINAL_BUFF_TOKENS and _lands_on_the_caster(effect):
            found.setdefault(token, {}).setdefault(by_a_summon, set()).add(dice.get("min") or 0)
        run, summon = (dice.get("min"), dice.get("max")), _on_the_casters_summons_only(effect)
        if (effect.get("effect_id") not in CASTS_A_SPELL_EFFECT_IDS or run in seen
                or summon and effect.get("effect_id") not in KEEPS_THE_CASTER_EFFECT_IDS):
            continue
        for child in (spell_lookup.get(run[0]) or {}).get("levels") or []:
            if child.get("grade") == run[1]:
                for token, raises in _final_raises(child, spell_lookup, by_a_summon or summon, seen | {run}).items():
                    for asked, percents in raises.items():
                        found.setdefault(token, {}).setdefault(asked, set()).update(percents)
    return found


def _sacrifice_scaling(spell: Mapping[str, Any], spell_lookup: Optional[Mapping[int, Mapping[str, Any]]]
                       ) -> Optional[Dict[str, Any]]:
    """The final percents a cast raises for each summon point it sacrifices, nothing without a summon, None when the summon's cost changes nothing."""
    raises = _final_raises((spell.get("levels") or [{}])[-1], spell_lookup or {})
    if not any(len(by_summon.get(True) or ()) > 1 for by_summon in raises.values()):
        return None
    stats = {}
    for token in filter(raises.__contains__, FINAL_BUFF_TOKENS):
        tiers = sorted(raises[token].get(True) or ())
        if not tiers or False in raises[token] or tiers != [tiers[0] * cost for cost in range(1, len(tiers) + 1)]:
            raise SystemExit("spell %s: its %s of %s are no steps of one summon point"
                             % (spell.get("ankama_id"), token, raises[token]))
        stats[token[len("buff_"):]] = {"base": 0, "per_stack": tiers[0], "max_effective": MOST_SUMMON_POINTS}
    return {"type": "summon_final", "stack_offset": 1, "selection_count": MOST_SUMMON_POINTS + 1,
            "stats": stats}


def _mp_buff_scaling(
    spell: Mapping[str, Any],
    spell_lookup: Optional[Mapping[int, Mapping[str, Any]]],
) -> Optional[Dict[str, Any]]:
    if not spell_lookup:
        return None
    levels = spell.get("levels") or []
    base_value = _max_characteristic_value(levels, 25)
    if base_value is None or base_value <= 0:
        return None
    triggered_id = _extract_triggered_spell_id(levels)
    if not isinstance(triggered_id, int) or triggered_id == spell.get("ankama_id"):
        return None
    triggered_spell = spell_lookup.get(triggered_id)
    if not triggered_spell:
        return None
    triggered_levels = triggered_spell.get("levels") or []
    if not _spell_has_mp_trigger(triggered_levels):
        return None
    per_stack = _max_characteristic_value(triggered_levels, 25)
    if per_stack is None or per_stack <= 0:
        return None
    max_effective = DEFAULT_MP_DAMAGE_STACK_CAP
    selection_count = max_effective + 1
    return {
        "type": "mp_buff",
        "stack_offset": 1,
        "selection_count": selection_count,
        "stats": {
            "pow": {
                "base": base_value,
                "per_stack": per_stack,
                "max_effective": max_effective,
            }
        },
    }


def _hit_buff_scaling(spell: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """A caster buff given on cast that grows each time the caster is hit, up to max_stack."""
    levels = spell.get("levels") or []
    if len(levels) != 1:
        return None
    level = levels[0]
    cap = level.get("max_stack")
    if not isinstance(cap, int) or cap <= 0:
        return None
    by_trigger: Dict[str, Dict[str, int]] = {"I": {}, "D": {}}
    for effect in level.get("effects", []):
        rows = by_trigger.get(str(effect.get("triggers") or "").upper())
        token = _stat_buff_token(effect)
        value = (effect.get("dice") or {}).get("min")
        if rows is None or not token or not _lands_on_the_caster(effect):
            continue
        stat = token.split("_")
        if len(stat) != 2 or not isinstance(value, int) or value <= 0 or stat[1] in rows:
            return None
        rows[stat[1]] = value
    stats = {stat: {"base": base, "per_stack": by_trigger["D"][stat], "max_effective": cap}
             for stat, base in by_trigger["I"].items() if stat in by_trigger["D"]}
    if not stats or set(stats) != set(by_trigger["D"]):
        return None
    return {"type": "hit_buff", "stack_offset": 1, "selection_count": cap + 1, "stats": stats}


def _max_characteristic_value(levels: Sequence[Mapping[str, Any]], characteristic: int) -> Optional[int]:
    values = _collect_characteristic_values(levels, characteristic)
    if not values:
        return None
    return max(values)


def _extract_triggered_spell_id(levels: Sequence[Mapping[str, Any]]) -> Optional[int]:
    for level in levels:
        for effect in level.get("effects", []):
            if effect.get("effect_id") != MP_TRIGGER_EFFECT_ID:
                continue
            dice = effect.get("dice") or {}
            linked_id = dice.get("min")
            if isinstance(linked_id, int):
                return linked_id
    return None


def _spell_has_mp_trigger(levels: Sequence[Mapping[str, Any]]) -> bool:
    for level in levels:
        for effect in level.get("effects", []):
            if effect.get("effect_id") != MP_TRIGGER_EFFECT_ID:
                continue
            triggers = (effect.get("triggers") or "").upper()
            if MP_DAMAGE_TRIGGER_TOKEN in triggers:
                return True
    return False


def _collect_characteristic_values(levels: Sequence[Mapping[str, Any]], characteristic: int) -> List[int]:
    values: List[int] = []
    for level in levels:
        for effect in level.get("effects", []):
            metadata = effect.get("effect_metadata") or {}
            if metadata.get("characteristic") != characteristic:
                continue
            dice = effect.get("dice") or {}
            try:
                value = int(dice.get("min"))
            except (TypeError, ValueError):
                continue
            values.append(value)
    return values


def _convert_variant_link(variant_link: Optional[Mapping[str, Any]]) -> Optional[Sequence[Any]]:
    if not variant_link:
        return None
    linked = variant_link.get("linked_spells") or []
    if len(linked) != 1 or variant_link.get("count", 2) != 2:
        return None
    linked_name = pick_name(linked[0].get("names", {}))
    if not linked_name:
        return None
    position = variant_link.get("position", 1)
    return (position, linked_name)


def pick_name(source: Mapping[str, Any]) -> str:
    for key in ("name_en", "name_fr", "name_es", "name_pt", "name_de", "en", "fr", "es", "pt", "de", "name"):
        value = source.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def render_block(spells_by_class: Mapping[str, List[SpellEntry]],
                 taken_by_class: Optional[Mapping[str, List[Dict[str, Any]]]] = None,
                 hp_share_by_class: Optional[Mapping[str, List[Dict[str, Any]]]] = None,
                 moves_by_class: Optional[Mapping[str, List[Dict[str, Any]]]] = None,
                 ap_back: Optional[Mapping[str, Any]] = None,
                 ap_not_counted: Optional[Mapping[str, List[Dict[str, Any]]]] = None,
                 ap_unsure: Optional[Mapping[str, List[Dict[str, Any]]]] = None,
                 gauges: Optional[Mapping[str, Dict[str, Any]]] = None,
                 marks: Optional[Mapping[str, Dict[str, Any]]] = None,
                 hands: Optional[Mapping[str, Dict[str, Any]]] = None,
                 elemental: Optional[Mapping[str, Dict[str, Any]]] = None,
                 state_casts: Optional[Mapping[str, List[Dict[str, Any]]]] = None) -> str:
    ordered_keys = ["default"] + [cls for cls in CHARACTER_CLASSES if cls in spells_by_class]
    lines: List[str] = [AUTO_START, AUTO_COMMENT, "DAMAGE_SPELLS = {"]
    for idx, key in enumerate(ordered_keys):
        entries = spells_by_class.get(key, [])
        trailing = "," if idx < len(ordered_keys) - 1 else ""
        lines.append(f"    {key!r}: [")
        for entry in entries:
            lines.extend(render_spell(entry))
        lines.append(f"    ]{trailing}")
    lines.append("}")
    if taken_by_class is not None:
        lines.extend(render_damage_taken(taken_by_class))
    if hp_share_by_class is not None:
        lines.extend(render_hp_share_hits(hp_share_by_class))
    if moves_by_class:
        lines.extend(render_counter_moves(moves_by_class))
    if ap_back:
        lines.extend(render_ap_back("AP_BACK", ap_back))
    if ap_not_counted:
        lines.extend(render_ap_back("AP_BACK_NOT_COUNTED", ap_not_counted))
    if ap_unsure:
        lines.extend(render_ap_back("AP_BACK_STATES_UNSURE", ap_unsure))
    if gauges:
        lines.extend(render_ap_back("CASTER_GAUGES", gauges))
    if marks:
        lines.extend(render_ap_back("REMOVAL_MARKS", marks))
    if hands:
        lines.extend(render_ap_back("CARD_HANDS", hands))
    if elemental:
        lines.extend(render_ap_back("ELEMENTAL_STATES", elemental))
    if state_casts:
        lines.extend(render_ap_back("STATE_CASTS", state_casts))
    lines.append(AUTO_END)
    lines.append("")
    return "\n".join(lines)


def render_damage_taken(taken_by_class: Mapping[str, List[Dict[str, Any]]]) -> List[str]:
    lines: List[str] = ["DAMAGE_TAKEN = {"]
    for key in [cls for cls in CHARACTER_CLASSES if taken_by_class.get(cls)]:
        lines.append(f"    {key!r}: [")
        for entry in taken_by_class[key]:
            text = pprint.pformat(entry, width=88, sort_dicts=False)
            lines.append(textwrap.indent(text, " " * 8) + ",")
        lines.append("    ],")
    lines.append("}")
    return lines


def render_hp_share_hits(hp_share_by_class: Mapping[str, List[Dict[str, Any]]]) -> List[str]:
    lines: List[str] = ["HP_SHARE_HITS = {"]
    for key in [cls for cls in ["default"] + CHARACTER_CLASSES if hp_share_by_class.get(cls)]:
        lines.append(f"    {key!r}: [")
        for entry in hp_share_by_class[key]:
            text = pprint.pformat(entry, width=88, sort_dicts=False)
            lines.append(textwrap.indent(text, " " * 8) + ",")
        lines.append("    ],")
    lines.append("}")
    return lines


def render_counter_moves(moves_by_class: Mapping[str, List[Dict[str, Any]]]) -> List[str]:
    lines: List[str] = ["COUNTER_MOVES = {"]
    for key in [cls for cls in CHARACTER_CLASSES if moves_by_class.get(cls)]:
        lines.append(f"    {key!r}: [")
        for entry in moves_by_class[key]:
            text = pprint.pformat(entry, width=88, sort_dicts=False)
            lines.append(textwrap.indent(text, " " * 8) + ",")
        lines.append("    ],")
    lines.append("}")
    return lines


def render_ap_back(name: str, by_class: Mapping[str, Any]) -> List[str]:
    lines: List[str] = [name + " = {"]
    for key in [cls for cls in CHARACTER_CLASSES if by_class.get(cls)]:
        text = pprint.pformat(by_class[key], width=100, sort_dicts=False, compact=True)
        lines.append(f"    {key!r}:")
        lines.append(textwrap.indent(text, " " * 8) + ",")
    lines.append("}")
    return lines


def _conditional_rows(ankama_id, elements, from_data=None):
    """{row index: trigger} this spell holds back."""
    wanted = dict(from_data or {})
    wanted.update(CONDITIONAL_ROWS.get(ankama_id) or {})
    if not wanted:
        return None
    for index in wanted:
        if index >= len(elements):
            raise RuntimeError(
                "spell %s has no row %d to hold back" % (ankama_id, index))
        if str(elements[index]).strip("'\"").startswith("buff"):
            raise RuntimeError(
                "row %d of spell %s is a buff, not damage" % (index, ankama_id))
    return dict(wanted)


def render_spell(entry: SpellEntry) -> List[str]:
    indent = " " * 8
    literal_levels = pprint.pformat(entry.level_requirements)
    lines: List[str] = [f"{indent}Spell({entry.name!r}, {literal_levels}, Effects("]
    lines.append(_format_literal(entry.non_crit_ranges, indent + "    ") + ",")
    if entry.crit_ranges is None:
        lines.append(f"{indent}    None,")
    else:
        lines.append(_format_literal(entry.crit_ranges, indent + "    ") + ",")
    elements_literal = "[" + ", ".join(entry.elements) + "]"
    lines.append(f"{indent}    {elements_literal},")
    if entry.steals is not None:
        steals_literal = "[" + ", ".join("True" if val else "False" for val in entry.steals) + "]"
        lines.append(f"{indent}    steals={steals_literal},")
    if entry.heals is not None:
        heals_literal = "[" + ", ".join("True" if val else "False" for val in entry.heals) + "]"
        lines.append(f"{indent}    heals={heals_literal},")
    closing = f"{indent})"
    extra_args: List[str] = []
    if entry.aggregates:
        aggregates_literal = pprint.pformat(entry.aggregates)
        extra_args.append(f"aggregates={aggregates_literal}")
    if entry.stacks not in (None, 1):
        extra_args.append(f"stacks={entry.stacks}")
    if entry.is_linked:
        extra_args.append(f"is_linked=({entry.is_linked[0]}, {entry.is_linked[1]!r})")
    if entry.buff_scaling:
        scaling_literal = pprint.pformat(entry.buff_scaling)
        extra_args.append(f"buff_scaling={scaling_literal}")
    if entry.casting:
        extra_args.append(f"casting={entry.casting!r}")
    if entry.ankama_id:
        extra_args.append(f"spell_id={entry.ankama_id}")
    if entry.conditional:
        extra_args.append(f"conditional={entry.conditional!r}")
    if entry.delayed:
        extra_args.append(f"delayed={entry.delayed!r}")
    if entry.delayed_crit is not None:
        extra_args.append(f"delayed_crit={entry.delayed_crit!r}")
    if entry.waiting_buffs:
        extra_args.append(f"waiting_buffs={entry.waiting_buffs!r}")
    if entry.stacks_on_recast:
        extra_args.append("stacks_on_recast=True")
    if entry.recast_needs_prey:
        extra_args.append("recast_needs_prey=True")
    if entry.caster_states:
        extra_args.append(f"caster_states={entry.caster_states!r}")
    if entry.counter:
        extra_args.append("counter=%s" % pprint.pformat(entry.counter, sort_dicts=False))
    if entry.drawn_hits:
        extra_args.append("drawn_hits=%s" % pprint.pformat(entry.drawn_hits, width=100, compact=True,
                                                           sort_dicts=False))
    if entry.held_hand:
        extra_args.append("held_hand=True")
    if extra_args:
        closing += ", " + ", ".join(extra_args)
    closing += ")"
    closing += ","
    lines.append(closing)
    return lines


def _format_literal(value: Any, indent: str) -> str:
    text = pprint.pformat(value, width=80, compact=False)
    return textwrap.indent(text, indent)


def update_constants_file(path: Path, block: str) -> None:
    text = path.read_text(encoding="utf-8")
    start = text.find(AUTO_START)
    end_marker_index = text.find(AUTO_END)
    if start == -1 or end_marker_index == -1:
        raise RuntimeError("Auto-generated markers not found in dofus_constants.py")
    end = end_marker_index + len(AUTO_END)
    # consume trailing newline(s)
    while end < len(text) and text[end] in "\r\n":
        end += 1
    existing_block = text[start:end]
    if existing_block == block:
        print("DAMAGE_SPELLS already up to date")
        return
    new_text = text[:start] + block + text[end:]
    path.write_text(new_text, encoding="utf-8")
    print(f"Updated DAMAGE_SPELLS in {path}")


SUFFIX_BY_VERSION = {"dofus3": "", "beta": "_beta", "dofus2": "_dofus2"}
CONSTANTS_BY_VERSION = {version: "dofus_constants%s.py" % suffix for version, suffix in SUFFIX_BY_VERSION.items()}


def _paths_match_version(args: argparse.Namespace) -> Optional[str]:
    """Error message when the file names are not from --game-version."""
    suffix = SUFFIX_BY_VERSION.get(args.game_version)
    if suffix is None:
        return None
    name = Path(args.constants).name.lower()
    expected = CONSTANTS_BY_VERSION[args.game_version]
    if name in CONSTANTS_BY_VERSION.values() and name != expected:
        return "--constants points at %s. For %s use %s." % (name, args.game_version, expected)
    for option, path in (("--class-json", args.class_json),
                         ("--spells-json", args.spells_json)):
        stem = Path(path).stem
        found = ""
        for candidate in SUFFIX_BY_VERSION.values():
            if candidate and stem.endswith(candidate):
                found = candidate
        if found != suffix:
            return (
                "%s points at %s, which carries the data of %s, but "
                "--game-version says %s. Pass the files of that version."
                % (option, Path(path).name,
                   _version_named(found), args.game_version)
            )
    return None


def _version_named(suffix: str) -> str:
    for version, candidate in SUFFIX_BY_VERSION.items():
        if candidate == suffix:
            return version
    return "another version"


def main(argv: Optional[Sequence[str]] = None) -> int:
    global CONDITIONAL_ROWS, NOT_A_SELF_BUFF, TARGET_CONDITIONS, SUMMON_MASK_LETTERS
    global ALLY_ONLY_MASKS, CARRIED_MASK_LETTER, ONE_ELEMENT_FACES, DELAYED_WHEN, DELAYED_ROWS
    global CLIENT_ONLY_EFFECTS, RAW_ZONES, BOMB_SPELLS, RECAST_STACKS, BOOSTS_AFTER_A_SKIPPED_TURN
    global BOOSTS_FROM_A_TARGET_STATE, MP_STACKS_FROM_THE_CARD, COUNTER_FROM_THE_CARD
    global AP_COST_GROWS, AP_GAIN_FROM_THE_CARD, ONE_STACK_FROM_ITS_OWN_STATE
    global BUFFS_WAIT_FOR_THEIR_TRIGGER, NO_HIT_PREVIEWS, ONE_HIT_IN_TWO_ZONES
    global CAST_FROM_ITS_FIRST_STACK, HIT_AND_POISON_OF_ONE_CAST, BUFFS_FROM_THE_SUMMON
    global PLANTED_ON_THE_TARGET, HELD_BUFFS, THE_CAST_VALUE_STAYS
    global BUFFS_OF_THE_SPELLS_RUN, PORTAL_POISONS_WAIT, HIT_BY_ANOTHER_SPELL, RUNES_TRIGGERED
    global RUN_ON_A_SUMMON, STEALS_OF_A_SUMMON, TWINS_OF_ANOTHER_KIND_DRAWN
    global CASTER_BUFF_CHARACTERISTICS, WEAPON_SKILL_READ_FROM_THE_CLIENT, MASK_STATES, CARRY_READ
    args = parse_args(argv)
    mismatch = _paths_match_version(args)
    if mismatch:
        print("Error: " + mismatch, file=sys.stderr)
        return 2
    CASTER_BUFF_CHARACTERISTICS = CASTER_BUFF_CHARACTERISTICS_BY_VERSION[args.game_version]
    WEAPON_SKILL_READ_FROM_THE_CLIENT = WEAPON_SKILL_READ_BY_VERSION[args.game_version]
    CONDITIONAL_ROWS = CONDITIONAL_ROWS_BY_VERSION[args.game_version]
    NOT_A_SELF_BUFF = NOT_A_SELF_BUFF_BY_VERSION[args.game_version]
    TARGET_CONDITIONS = TARGET_CONDITIONS_BY_VERSION[args.game_version]
    SUMMON_MASK_LETTERS = SUMMON_MASK_LETTERS_BY_VERSION[args.game_version]
    ALLY_ONLY_MASKS = ALLY_ONLY_MASKS_BY_VERSION[args.game_version]
    CARRIED_MASK_LETTER = CARRIED_MASK_LETTER_BY_VERSION[args.game_version]
    ONE_ELEMENT_FACES = ONE_ELEMENT_FACES_BY_VERSION[args.game_version]
    HIT_BY_ANOTHER_SPELL = HIT_BY_ANOTHER_SPELL_BY_VERSION[args.game_version]
    RUNES_TRIGGERED = RUNES_TRIGGERED_BY_VERSION[args.game_version]
    RUN_ON_A_SUMMON = RUN_ON_A_SUMMON_BY_VERSION[args.game_version]
    STEALS_OF_A_SUMMON = STEALS_OF_A_SUMMON_BY_VERSION[args.game_version]
    TWINS_OF_ANOTHER_KIND_DRAWN = TWINS_OF_ANOTHER_KIND_DRAWN_BY_VERSION[args.game_version]
    DELAYED_WHEN = DELAYED_WHEN_BY_VERSION[args.game_version]
    DELAYED_ROWS = DELAYED_ROWS_BY_VERSION[args.game_version]
    RECAST_STACKS = RECAST_STACKS_BY_VERSION[args.game_version]
    BOOSTS_AFTER_A_SKIPPED_TURN = BOOSTS_AFTER_A_SKIPPED_TURN_BY_VERSION[args.game_version]
    BOOSTS_FROM_A_TARGET_STATE = BOOSTS_FROM_A_TARGET_STATE_BY_VERSION[args.game_version]
    MP_STACKS_FROM_THE_CARD = MP_STACKS_FROM_THE_CARD_BY_VERSION[args.game_version]
    COUNTER_FROM_THE_CARD = COUNTER_FROM_THE_CARD_BY_VERSION[args.game_version]
    AP_COST_GROWS = AP_COST_GROWS_BY_VERSION[args.game_version]
    AP_GAIN_FROM_THE_CARD = AP_GAIN_FROM_THE_CARD_BY_VERSION[args.game_version]
    ONE_STACK_FROM_ITS_OWN_STATE = ONE_STACK_FROM_ITS_OWN_STATE_BY_VERSION[args.game_version]
    BUFFS_WAIT_FOR_THEIR_TRIGGER = BUFFS_WAIT_FOR_THEIR_TRIGGER_BY_VERSION[args.game_version]
    THE_CAST_VALUE_STAYS = THE_CAST_VALUE_STAYS_BY_VERSION[args.game_version]
    NO_HIT_PREVIEWS = NO_HIT_PREVIEWS_BY_VERSION[args.game_version]
    ONE_HIT_IN_TWO_ZONES = ONE_HIT_IN_TWO_ZONES_BY_VERSION[args.game_version]
    CAST_FROM_ITS_FIRST_STACK = CAST_FROM_ITS_FIRST_STACK_BY_VERSION[args.game_version]
    HIT_AND_POISON_OF_ONE_CAST = HIT_AND_POISON_OF_ONE_CAST_BY_VERSION[args.game_version]
    BUFFS_FROM_THE_SUMMON = BUFFS_FROM_THE_SUMMON_BY_VERSION[args.game_version]
    HELD_BUFFS = HELD_BUFFS_BY_VERSION[args.game_version]
    BUFFS_OF_THE_SPELLS_RUN = BUFFS_OF_THE_SPELLS_RUN_BY_VERSION[args.game_version]
    PORTAL_POISONS_WAIT = PORTAL_POISONS_WAIT_BY_VERSION[args.game_version]
    PLANTED_ON_THE_TARGET = PLANTED_ON_THE_TARGET_BY_VERSION[args.game_version]
    dofus2_rows = _dofus2_effect_rows(args.game_version, args.tag)
    CLIENT_ONLY_EFFECTS = _client_only_effects(dofus2_rows)
    RAW_ZONES = _raw_zones(dofus2_rows)
    BOMB_SPELLS = _bomb_spells(args.game_version, args.tag)
    class_data = load_json(args.class_json)
    all_spells = load_json(args.spells_json)
    CARRY_READ = CARRY_READ_BY_VERSION[args.game_version]
    MASK_STATES = frozenset(state for spell in all_spells for state in _states_swapped_by(spell)
                            if MASK_STATES_READ_BY_VERSION[args.game_version])
    spells_by_class = build_spell_map(class_data, all_spells)
    taken = build_damage_taken_map(class_data, all_spells)
    known = {class_name: {entry.ankama_id for entry in entries}
             | {entry["spell_id"] for entry in taken.get(class_name) or []}
             for class_name, entries in spells_by_class.items()}
    gauges = build_caster_gauges(class_data, all_spells, args.game_version, known)
    mark_the_carriers(spells_by_class, gauges, all_spells)
    moves = build_counter_moves_map(class_data, all_spells, spells_by_class)
    ap_back = build_ap_back_map(class_data, all_spells, args.game_version, spells_by_class, dofus2_rows)
    leave_out_the_gauge_ap(ap_back[1], gauges)
    block = render_block(spells_by_class, taken, build_hp_share_map(class_data, all_spells), moves,
                         *ap_back, gauges,
                         build_removal_marks(class_data, all_spells, args.game_version, known, spells_by_class),
                         build_card_hands(class_data, all_spells, args.game_version, known),
                         build_elemental_states(class_data, all_spells, args.game_version, known, ap_back[0]),
                         build_state_casts_map(class_data, all_spells, known))
    update_constants_file(args.constants, block)
    return 0


if __name__ == "__main__":
    # Run as the module ap_given_back imports, which reads the tables main() fills
    if __spec__ is None:
        import generate_damage_spells as module
    else:
        from itemscraper import generate_damage_spells as module
    raise SystemExit(module.main())
