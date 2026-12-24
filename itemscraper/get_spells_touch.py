#!/usr/bin/env python3
"""
Build the Dofus Touch damage spells per class from the Touch backend.

Output: fashionistapulp/dofus_constants_touch_spells.py
"""

from __future__ import annotations

import argparse
import io
import itertools
import json
import pprint
import re
import sys
import textwrap
from pathlib import Path

import requests

import touch_channels

LANGS = ['fr', 'en', 'es', 'pt', 'de']
CONFIG_URL = touch_channels.config_url('login')
FALLBACK_DATA_URL = touch_channels.fallback_data_url('login')
UA = "Dofus/2 CFNetwork"
WEB_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'fashionistapulp'))

from fashionistapulp.reserved_filenames import safe_asset_stem  # noqa: E402

# Spell icons live on the assets CDN, prefixed "sort_".
SPELL_ICON_URL = "%s/gfx/spells/sort_%s.png"
SPELLS_ROOT = (Path(__file__).resolve().parent.parent / 'fashionsite' / 'chardata'
               / 'static' / 'chardata' / 'spells')
SPELLS_STATIC = SPELLS_ROOT / 'touch'
MODULE_DIR = Path(__file__).resolve().parent.parent / 'fashionistapulp' / 'fashionistapulp'

# 96-100 elemental damage, 91-95 elemental steals (same hit, heals the caster).
DAMAGE_EFFECTS = {96: 'water', 97: 'earth', 98: 'air', 99: 'fire', 100: 'neutral',
                  91: 'water', 92: 'earth', 93: 'air', 94: 'fire', 95: 'neutral'}
STEAL_EFFECTS = frozenset((91, 92, 93, 94, 95))
# The token of a steal row that lands beside a damage row of its element
STEAL_TOKEN = 'steal_%s'

# "PV rendus (Feu)" and its likes, each raised by the stat of its element
HEAL_EFFECTS = {108: 'fire', 3005: 'air', 3007: 'water', 3009: 'earth', 3011: 'neutral'}
HEAL_TOKEN = 'heal_%s'
CAST_EFFECT = 1160

# "#1 a #2 (meilleur element)": one hit in the caster's best element
BEST_ELEMENT_EFFECT = 1200

# Same label as the Dofus 3 table
BEST_ELEMENT_LABEL = 'Hit in best element'
# The same, on rows the game draws one of; spells_view translates both
RANDOM_ELEMENT_LABEL = 'Hit in one random element'

# Not read: 293 (base damage bonus)

# Buffs and steals in points (1033/1078 are %). A steal counts as a self-buff
CHARACTERISTIC_EFFECTS = {
    138: 'buff_pow',
    418: 'buff_cridam',
    118: 'buff_str', 119: 'buff_agi', 123: 'buff_cha', 126: 'buff_int',
    124: 'buff_wis', 125: 'buff_vit',
    271: 'buff_str', 268: 'buff_agi', 266: 'buff_cha', 269: 'buff_int',
    270: 'buff_wis', 267: 'buff_vit',
}
# Read when they reach the caster on every hit and roll nothing
FIXED_BUFF_EFFECTS = {112: 'buff_dam', 115: 'buff_ch', 414: 'buff_pshdam', 2800: 'buff_permedam',
                      2804: 'buff_perrandam', 2812: 'buff_perspedam'}
BUFF_EFFECTS = dict(CHARACTERISTIC_EFFECTS)
BUFF_EFFECTS.update(FIXED_BUFF_EFFECTS)
ROW_EFFECTS = dict(DAMAGE_EFFECTS)
ROW_EFFECTS.update(BUFF_EFFECTS)

# Buffs that don't reach the caster, with the description fragment that says so
NOT_A_SELF_BUFF = {
    52: 'augmente la puissance de tous les alli',          # Enutrof Cupidite
    9919: 'puissance des invocations',                     # Osamodas Crocs du Mulou
    3215: 'Sur un alli',                                   # Foggernaut Evolution
    9685: 'bonus Puissance sur les alli',                  # Osamodas Fouet
    # Ecaflip Roulette: fires one random effect
    7449: 'effet al',
    # Masqueraider, Masque du Psychopathe: the turn already counts its caster under this mask
    6117: 'par lanceur et ses alli',
}

# A kept buff whose description names one of these must be settled in a table
SOMEBODY_ELSE = ('invocation', 'alli', 'adversaire', 'ennemi')

BUFFS_THE_CASTER_TOO = {
    # Cra, Maitrise de l'Arc: allies and the caster
    5523: 'plus important sur le lanceur',
    # Iop, Puissance
    8137: 'le lanceur gagne',
    # Ecaflip, Perception
    7463: 'plus faible sur les alli',
    # Rogue, Dernier Souffle
    2810: 'Puissance du lanceur',
    # Xelor, Vortex: when the caster is targeted
    9737: 'Si le lanceur est cibl',
    # Foggernaut, Scaphandre
    3202: 'du lanceur et des alli',
    # Masqueraider, Furia
    6115: 'augmente les Dommages du lanceur',
    # Cra, Fleche Explosive
    5707: 'la puissance du lanceur et de ses alli',
    # Xelor, Poussiere Temporelle: a Wisdom steal
    8031: 'vole de la Sagesse aux adversaires',
    # Sram, Larcin: an Intelligence steal
    8747: "l'Intelligence",
    # Masqueraider, Boliche: the pushback damage is the caster's
    6097: 'si le lanceur est sous l',
}

# Buffs the caster only gets on its next turn, with the description fragment that says so
CASTER_GETS_IT_NEXT_TURN = {
    9737: 'sont appliqu\u00e9s au tour suivant',             # Xelor, Vortex
}
# What such a buff waits for; the site reads this
NEXT_TURN_BUFF = 'later_turn'

WEAPON_DAMAGE_EFFECT = 2808
WEAPON_DAMAGE_BUFF = 'buff_perweadam_weapon'
COMMON_SPELL_TYPE = 21
# On an item: teaches the spell of the spell level its value names
TEACHES_A_SPELL_EFFECT = 604

ELEMENT_TOKEN_TO_CONST = {'earth': 'EARTH', 'fire': 'FIRE', 'water': 'WATER',
                          'air': 'AIR', 'neutral': 'NEUTRAL'}
# Buff rows are quoted strings, like in the Dofus 2 and 3 tables
ELEMENT_TOKEN_TO_CONST.update(
    {token: repr(token) for token in (*BUFF_EFFECTS.values(), WEAPON_DAMAGE_BUFF)})
ELEMENT_TOKEN_TO_CONST.update(
    {STEAL_TOKEN % token: ELEMENT_TOKEN_TO_CONST[token] for token in set(DAMAGE_EFFECTS.values())})
# A face of a best-element hit that lands beside named rows
BESIDE_TOKEN = 'beside_%s'
ELEMENT_TOKEN_TO_CONST.update(
    {BESIDE_TOKEN % token: ELEMENT_TOKEN_TO_CONST[token] for token in set(DAMAGE_EFFECTS.values())})
ELEMENT_TOKEN_TO_CONST.update(
    {HEAL_TOKEN % token: ELEMENT_TOKEN_TO_CONST[token] for token in set(HEAL_EFFECTS.values())})
STATE_POISON_TOKEN = 'state_poison_%s'
ELEMENT_TOKEN_TO_CONST.update(
    {STATE_POISON_TOKEN % token: ELEMENT_TOKEN_TO_CONST[token]
     for token in set(DAMAGE_EFFECTS.values())})

# Touch breed id -> Fashionista class name; a breed the channel's Breeds table lacks is skipped
CLASS_ID_TO_NAME = {
    1: 'Feca', 2: 'Osamodas', 3: 'Enutrof', 4: 'Sram', 5: 'Xelor', 6: 'Ecaflip',
    7: 'Eniripsa', 8: 'Iop', 9: 'Cra', 10: 'Sadida', 11: 'Sacrier', 12: 'Pandawa',
    13: 'Rogue', 14: 'Masqueraider', 15: 'Foggernaut', 21: 'Bellaphone',
}


def resolve_config(channel=touch_channels.DEFAULT_CHANNEL):
    """Return (dataUrl, assetsUrl) from the client config of the channel."""
    try:
        cfg = requests.get(touch_channels.config_url(channel) + '?lang=fr',
                           headers={'User-Agent': UA}, timeout=30).json()
        return ((cfg.get('dataUrl') or touch_channels.fallback_data_url(channel)).rstrip('/'),
                (cfg.get('assetsUrl') or '').rstrip('/'))
    except Exception:
        return touch_channels.fallback_data_url(channel), ''


def class_spells(breeds, spells):
    """{class: [spell rows]} for the whole book, damage spells or not."""
    out = {}
    for bid, app_name in CLASS_ID_TO_NAME.items():
        breed = breeds.get(str(bid))
        if breed is None:
            continue
        out[app_name] = [spells[str(sid)] for sid in breed.get('breedSpellsId') or []
                         if str(sid) in spells]
    return out


def icon_stem(name):
    """The file name, without its extension, of the icon of a spell of this name."""
    return safe_asset_stem(re.sub(r'[\\/*?:"<>|]', '', name).strip())


def unchanged_spell_names(by_class, spells, reference, icon_folder=None):
    """The names of class spells whose (name, iconId) are the same in the reference spell table and, given icon_folder, whose icon that folder really holds."""
    same = set()
    for class_spells in by_class.values():
        for s in class_spells:
            now = spells.get(str(s['id'])) or {}
            before = reference.get(str(s['id'])) or {}
            pair = (now.get('nameId'), now.get('iconId'))
            if now.get('iconId') is None or pair != (before.get('nameId'), before.get('iconId')):
                continue
            name = s.get('name') or s.get('nameId')
            if icon_folder is None or (Path(icon_folder) / ('%s.png' % icon_stem(name))).is_file():
                same.add(name)
    return same


def download_spell_images(by_class, spells, assets_url, dest_dir=None, skip_names=()):
    """Save each class spell's icon 96x96 as chardata/spells/touch/<French name>.png, leaving out skip_names."""
    dest_dir = Path(dest_dir) if dest_dir else SPELLS_STATIC
    try:
        from PIL import Image
    except ImportError:
        print("  Pillow not installed; skipping spell images", file=sys.stderr)
        return
    if not assets_url:
        print("  no assetsUrl; skipping spell images", file=sys.stderr)
        return
    dest_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    seen, written, missing = set(), 0, 0
    for class_spells in by_class.values():
        for s in class_spells:
            name = s.get('name') or s.get('nameId')
            if not name or name in seen or name in skip_names:
                continue
            seen.add(name)
            icon_id = (spells.get(str(s['id'])) or {}).get('iconId')
            if icon_id is None:
                continue
            dest = dest_dir / ('%s.png' % icon_stem(name))
            try:
                r = session.get(SPELL_ICON_URL % (assets_url, icon_id),
                                headers={'User-Agent': WEB_UA}, timeout=30)
                if r.status_code != 200 or not r.content:
                    missing += 1
                    continue
                img = Image.open(io.BytesIO(r.content)).convert('RGBA').resize((96, 96), Image.LANCZOS)
                out = io.BytesIO()
                img.save(out, format='PNG')
                dest.write_bytes(out.getvalue())
                written += 1
            except Exception:
                missing += 1
    print(f"  spell images: written={written} missing={missing}")


def fetch_table(data_url, cls, lang='fr'):
    return requests.post(f"{data_url}/data/map", json={'class': cls, 'lang': lang},
                         headers={'User-Agent': UA, 'Accept': 'application/json'},
                         timeout=180).json()


# Row triggers: "I" on cast, "TB" at turn begin, "TE" at turn end
DELAYED_TRIGGERS = {'TB': 'turn_begin', 'TE': 'turn_end'}

# "DP": the target suffers trap damage, "Y": a Telefrag is generated; what the row waits for, the site reads these
CONDITIONAL_TRIGGERS = {'DP': 'trap_damage', 'Y': 'telefrag_generated'}


def when_it_lands(triggers):
    """The moment a row waits for, or None when it lands with the cast."""
    codes = {code for code in str(triggers or '').split('|') if code}
    if len(codes) != 1:
        return None
    code = next(iter(codes))
    return DELAYED_TRIGGERS.get(code) or CONDITIONAL_TRIGGERS.get(code)


def _check_triggers(spell, rank):
    """Stop on a damage row of the cast that waits for a trigger or a delay no rule reads."""
    for key in ('effects', 'criticalEffect'):
        rows = rank.get(key) or []
        real = {DAMAGE_EFFECTS[row['effectId']] for row in rows
                if row.get('effectId') in DAMAGE_EFFECTS and not row.get('isPreview')}
        for row in rows:
            codes = {code for code in str(row.get('triggers') or '').split('|') if code}
            # A preview row is the line only when no real row of its element is there
            feeds = not row.get('isPreview') or DAMAGE_EFFECTS.get(row.get('effectId')) not in real
            if (row.get('effectId') in DAMAGE_EFFECTS and feeds
                    and codes and codes != {'I'} and when_it_lands(row.get('triggers')) is None):
                raise SystemExit('touch spell %s has a damage row on trigger %r, which no rule '
                                 'reads yet' % (spell.get('id'), row.get('triggers')))
            if row.get('delay') and (row.get('effectId') in DAMAGE_EFFECTS
                                     or row.get('effectId') == BEST_ELEMENT_EFFECT
                                     or (row.get('effectId') in CHARACTERISTIC_EFFECTS
                                         and codes != {'I'})):
                raise SystemExit('touch spell %s has a row with a delay of %s on effect %s, '
                                 'which no rule reads yet'
                                 % (spell.get('id'), row.get('delay'), row.get('effectId')))


# No neutral: it scales on Strength like Earth, so it is never the best
BEST_ELEMENT_TOKENS = ('earth', 'fire', 'water', 'air')

# Spells whose only damage is the best-element row, with the fragment that says so
BEST_ELEMENT_IS_THE_WHOLE_HIT = {
    5513: 'occasionne des dommages dans le meilleur ',   # Cra, Fleche Cinglante
    5901: 'occasionne des dommages dans le meilleur ',   # Sacrieur, Punition
    6095: 'occasionne des dommages dans son meilleur ',  # Zobal, Carnavalo
    7987: 'occasionne des dommages dans le meilleur ',   # Xelor, Vol du Temps
    8131: 'dommages en croix dans le meilleur ',         # Iop, Epee Divine
    8133: 'occasionne des dommages dans le meilleur ',   # Iop, Intimidation
    9685: 'occasionne des dommages dans le meilleur ',   # Osamodas, Fouet
    12433: 'occasionne des dommages dans le meilleur ',  # Sacrieur, Projection
    13569: 'occasionne des dommages dans le meilleur ',  # Bellaphone, Domoko
    13769: 'occasionne des d\u00e9g\u00e2ts dans le meilleur ',  # Bellaphone, Nogdra
    13771: 'occasionne des dommages dans le meilleur ',  # Bellaphone, Drosera
}

# Left out: 6997 (the thrown target deals it)


def _says(spell, quotes):
    """True when the table lists the spell; stops if its description lost the quote."""
    quote = quotes.get(spell.get('id'))
    if quote is None:
        return False
    if quote.lower() not in _description_of(spell).lower():
        raise SystemExit('touch spell %s no longer says %r; re-read it before regenerating'
                         % (spell.get('id'), quote))
    return True


def _best_element_is_the_whole_hit(spell):
    """True when Ankama's sentence says the best-element row is the caster's hit."""
    quote = BEST_ELEMENT_IS_THE_WHOLE_HIT.get(spell.get('id'))
    if quote is None:
        return False
    text = spell.get('descriptionId') or ''
    if isinstance(text, dict):
        text = text.get('fr') or ''
    if quote.lower() not in str(text).lower():
        raise SystemExit(
            'touch spell %s no longer says %r, so nothing says its '
            'best-element row is damage the caster deals. Re-read Ankama '
            'before regenerating. It now says: %r'
            % (spell.get('id'), quote, str(text)[:200]))
    return True


# Mask letters naming only summons (static or not, allied or enemy)
SUMMON_MASK_LETTERS = frozenset('iIsS')
# a and A are every ally and every enemy, summons included
EVERY_FIGHTER_MASK_LETTERS = frozenset('aA')
ENEMY_ONLY_MASK = frozenset('A')
ALLY_ONLY_MASKS = (frozenset('a'),)


def _mask_letters(effect):
    return {token for token in str(effect.get('targetMask') or '').split(',')
            if len(token) == 1}


def _same_hit(effect):
    """Row token, zone and mask gates (states, exclusions), shared by the faces of one hit."""
    gates = frozenset(token for token in str(effect.get('targetMask') or '').split(',')
                      if len(token) > 1)
    return DAMAGE_EFFECTS[effect.get('effectId')], effect.get('rawZone'), gates


def _summons_only(effect):
    letters = _mask_letters(effect)
    return bool(letters) and letters <= SUMMON_MASK_LETTERS


def _spares_summons(effect):
    letters = _mask_letters(effect)
    return bool(letters) and not letters & (SUMMON_MASK_LETTERS
                                            | EVERY_FIGHTER_MASK_LETTERS)


# "E580" in a mask: the target is in state 580; "e580": it is not; "*E891": the caster is
TARGET_STATE_TOKEN = re.compile(r'^E\d+$')

# What the line a target in a state takes, in place of the plain one, waits for; the site reads this
TARGET_STATE_COPY = 'target_in_a_state'

# What a hit for a caster in a state, on the other enemies in a state or on a poison waits for; the site reads these
CASTER_STATE_COPY = 'caster_in_a_state'
OTHERS_IN_THE_STATE = 'others_in_the_state'
POISON_SUFFERED = 'poison_damage'
# Damage suffered as a turn begins or ends
POISON_TRIGGERS = {'DTB', 'DTE'}

CASTER_STATE_TOKEN = re.compile(r'^\*E(\d+)$')


def _caster_states(effect):
    """The states a row needs its caster in."""
    return {found.group(1) for found in map(CASTER_STATE_TOKEN.match,
                                            str(effect.get('targetMask') or '').split(','))
            if found}


def _line_of_a_caster_state(effect, effect_list, assumed=frozenset()):
    """A row dealt in place of the plain line its effect list writes for a caster out of the state.

    The states in assumed are the other way round: the turn has its caster in them.
    """
    if assumed and {'*e%s' % state for state in assumed} & set(
            str(effect.get('targetMask') or '').split(',')):
        return True
    if _target_states(effect):
        return False
    token = DAMAGE_EFFECTS.get(effect.get('effectId'))
    return any('*e%s' % state in str(other.get('targetMask') or '').split(',')
               for state in _caster_states(effect) - assumed for other in effect_list
               if DAMAGE_EFFECTS.get(other.get('effectId')) == token
               and (token or other.get('effectId') == effect.get('effectId')))


def _states_worn_for_good(ranks):
    """The states a row puts on the caster with no end."""
    return {str(row.get('value')) for level in ranks for key in ('effects', 'criticalEffect')
            for row in level.get(key) or ()
            if row.get('effectId') == STATE_ON and row.get('duration') == -1
            and 'C' in _mask_letters(row)}


def _assumed_states(ranks):
    """The states a class wears for good that a row read of its spells needs, the row having no plain line."""
    lists = [level.get(key) or [] for level in ranks for key in ('effects', 'criticalEffect')]
    worn = _states_worn_for_good(ranks)
    return frozenset(state for rows in lists for row in rows
                     if row.get('effectId') in ROW_EFFECTS and not row.get('isPreview')
                     and not _line_of_a_caster_state(row, rows)
                     for state in _caster_states(row) & worn)


def _lands_on_the_caster(effect, self_cast):
    letters = _mask_letters(effect)
    zone = str(effect.get('rawZone') or 'P').split(',')
    return 'C' in letters or bool(
        self_cast and letters & {'c', 'a'} and (len(zone) < 2 or zone[1] == '0'))


def _target_states(effect):
    """The states a row needs its target in."""
    return frozenset(token for token in str(effect.get('targetMask') or '').split(',')
                     if TARGET_STATE_TOKEN.match(token))


CASTER_LINEAGE_TOKEN = re.compile(r'^\*Bl\d+$')


def _caster_lineage_gated(effect):
    return any(CASTER_LINEAGE_TOKEN.match(token)
               for token in str(effect.get('targetMask') or '').split(','))


# The second copy of a row, alike in every field but its place, is a hit of its own
REPEATED_HIT_TOKEN = '%s_hit_%d'
REPEATED_HIT = re.compile(r'^(.+)_hit_\d+$')


def _same_row(effect):
    return tuple(sorted((key, repr(value)) for key, value in effect.items() if key != 'order'))


def element_const(token):
    """The element constant a row token writes."""
    repeated = REPEATED_HIT.match(str(token))
    return ELEMENT_TOKEN_TO_CONST[repeated.group(1) if repeated else token]


def _hit_key(effect):
    return (DAMAGE_EFFECTS[effect.get('effectId')], effect.get('targetMask'), effect.get('rawZone'),
            effect.get('triggers'), bool(effect.get('isPreview')))


def _steals_beside_their_hit(effect_list):
    """Ids of the steal rows that land beside a damage row of their element, mask, zone and trigger."""
    hits = {_hit_key(e) for e in effect_list
            if e.get('effectId') in DAMAGE_EFFECTS and e.get('effectId') not in STEAL_EFFECTS}
    return {id(e) for e in effect_list
            if e.get('effectId') in STEAL_EFFECTS and _hit_key(e) in hits}


# "v50" in a mask: the target has more than 50% of its life; "V50": it has no more than that
TARGET_ABOVE_LIFE_TOKEN = re.compile(r'^v\d+$')


def _extra_hits_on_a_healthy_target(effect_list):
    """Ids of the damage rows a target high on life takes on top of the plain row of their element, zone and trigger."""
    def aim(effect):
        tokens = [token for token in str(effect.get('targetMask') or '').split(',') if token]
        return (DAMAGE_EFFECTS[effect['effectId']], effect.get('rawZone'), effect.get('triggers'),
                frozenset(token for token in tokens if not TARGET_ABOVE_LIFE_TOKEN.match(token)),
                any(TARGET_ABOVE_LIFE_TOKEN.match(token) for token in tokens))

    aims = [(id(effect), aim(effect)) for effect in effect_list
            if effect.get('effectId') in DAMAGE_EFFECTS and not effect.get('isPreview')]
    plain = {found[:-1] for _id, found in aims if not found[-1]}
    return {row for row, found in aims if found[-1] and found[:-1] in plain}


def collect_damage(effect_list, best_element_rows=False, on_ally=None, on_state=None,
                   self_cast=False, beside=False, assumed=frozenset()):
    """One effect list -> {row token: (min, max, when)}, strongest line per token."""
    out = {}
    effect_list = effect_list or []
    # A hit with its own line on summons keeps the line the other targets take
    spared = {_same_hit(e) for e in effect_list
              if e.get('effectId') in DAMAGE_EFFECTS and _spares_summons(e)}
    # An enemy takes its own line; one that only allies take goes to on_ally
    on_enemies = {DAMAGE_EFFECTS[e.get('effectId')] for e in effect_list
                  if e.get('effectId') in DAMAGE_EFFECTS
                  and _mask_letters(e) == ENEMY_ONLY_MASK}
    paired = _steals_beside_their_hit(effect_list)
    extra = _extra_hits_on_a_healthy_target(effect_list)
    best_tokens = tuple(BESIDE_TOKEN % token if beside else token for token in BEST_ELEMENT_TOKENS)
    best_spares_summons = any(
        e.get('effectId') == BEST_ELEMENT_EFFECT and _spares_summons(e) for e in effect_list)

    def route(e):
        """(tokens, True when only allies take it) of a row read, else None."""
        eid = e.get('effectId')
        if eid in BUFF_EFFECTS and _caster_lineage_gated(e):
            return None
        if ((eid in DAMAGE_EFFECTS or (eid == BEST_ELEMENT_EFFECT and best_element_rows))
                and _caster_lineage_gated(e)):
            raise SystemExit('a touch damage row lands only for one Bellaphone lineage (%s); '
                             'that shape has no rule yet' % e.get('targetMask'))
        if ((eid in ROW_EFFECTS or eid == BEST_ELEMENT_EFFECT)
                and _line_of_a_caster_state(e, effect_list, assumed)):
            return None
        if eid == BEST_ELEMENT_EFFECT and best_element_rows:
            if _caster_states(e) - assumed or (best_spares_summons
                                     and _mask_letters(e) & SUMMON_MASK_LETTERS):
                return None
            # One row per element, emit_aggregates groups them as one hit
            return best_tokens, False
        if eid not in ROW_EFFECTS:
            return None
        # A buff or steal only a target in a state gives is not the caster's on a plain target
        if eid in BUFF_EFFECTS and _target_states(e):
            return None
        # A delay is the number of turns before the buff lands, so the turn of the cast never has it
        if eid in BUFF_EFFECTS and e.get('delay'):
            return None
        if eid in FIXED_BUFF_EFFECTS and (
                not _lands_on_the_caster(e, self_cast) or e.get('isPreview') or e.get('random')
                or e.get('triggers') != 'I' or (e.get('diceSide') or 0) > (e.get('diceNum') or 0)):
            return None
        token = STEAL_TOKEN % ROW_EFFECTS[eid] if id(e) in paired else ROW_EFFECTS[eid]
        if eid in DAMAGE_EFFECTS and _summons_only(e) and _same_hit(e) in spared:
            return None
        if (eid in DAMAGE_EFFECTS and _mask_letters(e) in ALLY_ONLY_MASKS
                and ROW_EFFECTS[eid] in on_enemies):
            return ((token,), True) if on_ally is not None else None
        return (token,), False

    routes = [(e, route(e)) for e in effect_list]
    plain = {found[0][0] for e, found in routes
             if found and not found[1] and e.get('effectId') in DAMAGE_EFFECTS
             and not _target_states(e)}
    held = {}
    copies = {}
    for e, found in routes:
        if found is None:
            continue
        tokens, allies_only = found
        target = on_ally if allies_only else out
        if (not allies_only and e.get('effectId') in DAMAGE_EFFECTS and _target_states(e)
                and tokens[0] in plain):
            # The plain line is the hit; the one on a target in a state is held apart
            target = held
        lo = e.get('diceNum') or 0
        hi = e.get('diceSide') or 0
        if hi < lo:                          # diceSide==0 (or < min) => fixed hit
            hi = lo
        if e.get('effectId') in DAMAGE_EFFECTS and not e.get('isPreview'):
            seen = copies.setdefault(_same_row(e), [])
            seen.append((tokens[0], (lo, hi, when_it_lands(e.get('triggers')))))
            if len(seen) > 1:
                if target is not out or e.get('effectId') in STEAL_EFFECTS:
                    raise SystemExit('a touch damage row comes twice on a steal, an ally-only '
                                     'or a state line; that shape has no rule yet')
                out[REPEATED_HIT_TOKEN % (tokens[0], len(seen))] = seen[0][1]
                continue
        when = when_it_lands(e.get('triggers'))
        if id(e) in extra:
            token = REPEATED_HIT_TOKEN % (tokens[0], 2)
            if target is not out or id(e) in paired or token in out:
                raise SystemExit('a touch row for a target high on life meets a steal, an ally-only '
                                 'line or a second hit; that shape has no rule yet')
            out[token] = (lo, hi, when)
            continue
        for elem in tokens:
            prev = target.get(elem)
            if (prev is not None and prev[2] != when
                    and {prev[2], when} & set(CONDITIONAL_TRIGGERS.values())):
                raise SystemExit('a touch row waiting for a trigger meets another line of its '
                                 'element; that shape has no rule yet')
            if prev is None or lo + hi > prev[0] + prev[1]:
                target[elem] = (lo, hi, when)
    for token, line in held.items():
        if on_state is not None and line[0] + line[1] > out[token][0] + out[token][1]:
            on_state[token] = line
    for seen in copies.values():
        if len(seen) > 1 and out.get(seen[0][0]) != seen[0][1]:
            raise SystemExit('a touch damage row comes twice beside another line of its element; '
                             'that shape has no rule yet')
    return out


def _repeated_hits(rows):
    return {token for token in rows if REPEATED_HIT.match(str(token))}


# dice min names the placed spell (a bomb monster for 1008), dice max its grade
PLACED_BY_EFFECT = {
    400: ('trap', 'trap'),
    401: ('glyph', 'turn_begin'),
    402: ('glyph', 'turn_end'),
    1091: ('glyph', 'aura'),
    1008: ('bomb', 'bomb'),
}
BOMB_EFFECT_ID = 1008
# The table naming each bomb monster's explosion spell
BOMB_TABLE = 'SpellBombs'
# Damage that waits for something (an enemy, a detonation, a state); the rest is only late
PLACED_WAITS = frozenset(('trap', 'bomb', 'glyph', 'aura', 'state'))
# The heads generate_damage_spells.py writes; the site reads these
PLACED_LABELS = {'trap': 'Trap damage', 'glyph': 'Glyph damage', 'bomb': 'Bomb damage'}
# "A,*E951": a placement made only in that state
STATE_IN_TARGET_MASK = re.compile(r'\b\*?[eE]\d+\b')


def placed_child(effect, spells, bombs):
    """(spell id, grade) of the thing a placing effect puts down, or None."""
    effect_id = effect.get('effectId')
    if effect_id not in PLACED_BY_EFFECT:
        return None
    target, grade = effect.get('diceNum'), effect.get('diceSide')
    if effect_id == BOMB_EFFECT_ID:
        target = ((bombs or {}).get(str(target)) or {}).get('explodSpellId')
    if not target or str(target) not in (spells or {}):
        return None
    return int(target), int(grade or 0)


def child_rank(child, grade, spell_levels):
    """The child's record at that grade: rank N is its Nth level."""
    level_ids = child.get('spellLevels') or []
    if not 1 <= grade <= len(level_ids):
        return {}
    return spell_levels.get(str(level_ids[grade - 1])) or {}


def sum_of_line(line):
    return line[0] + line[1]


def _damage_only(rows):
    return {token: value for token, value in rows.items()
            if not str(token).startswith('buff_')}


def placed_blocks(placements, gated, spells, spell_levels):
    """One block per placed thing, its rows read at the grade each rank places."""
    blocks = []
    for (effect_id, child_id), grades in placements.items():
        child = spells[str(child_id)]
        per_nc, per_cr, tokens = [], [], []
        state_nc, state_cr = [], []
        for grade in grades:
            rank = child_rank(child, grade, spell_levels) if grade else {}
            for key in ('effects', 'criticalEffect'):
                if any(row.get('effectId') == BEST_ELEMENT_EFFECT
                       for row in (rank.get(key) or [])):
                    raise SystemExit(
                        'touch spell %s places %s, which hits in the best '
                        'element; that block has no rule yet'
                        % (effect_id, child_id))
            state_nc.append({})
            state_cr.append({})
            nc = _damage_only(collect_damage(rank.get('effects'), on_state=state_nc[-1]))
            cr = _damage_only(collect_damage(rank.get('criticalEffect'), on_state=state_cr[-1]))
            per_nc.append(nc)
            per_cr.append(cr)
            for token in list(nc) + list(cr):
                if token not in tokens:
                    tokens.append(token)
        if not tokens:
            continue
        kind, when = PLACED_BY_EFFECT[effect_id]
        if (effect_id, child_id) in gated:
            when = 'state'
        blocks.append({'kind': kind, 'when': when, 'tokens': tokens,
                       'per_nc': per_nc, 'per_cr': per_cr})
        held = [token for token in tokens if any(token in level for level in state_nc + state_cr)]
        if held:
            if when == 'state' or any(level.get(token, (0, 0, None))[2]
                                      for level in state_nc + state_cr for token in held):
                raise SystemExit('touch spell %s places %s, whose line on a target in a state waits for '
                                 'something else; that shape has no rule yet' % (effect_id, child_id))
            blocks.append({'kind': kind, 'when': TARGET_STATE_COPY, 'tokens': held,
                           'per_nc': state_nc, 'per_cr': state_cr})
    return blocks


def _own_groups(aggregates, elements):
    """The spell's own rows as groups, so a placed block can follow them."""
    if aggregates:
        return [(label, list(indices)) for label, indices in aggregates]
    damage = [index for index, token in enumerate(elements)
              if not str(token).startswith('buff_')]
    groups = [('', damage)] if damage else []
    groups.extend(('', [index]) for index, token in enumerate(elements)
                  if str(token).startswith('buff_'))
    return groups


# Touch uses the same percentage crit as Dofus
CASTING_FIELDS = {'ap': 'apCost', 'per_turn': 'maxCastPerTurn',
                  'per_target': 'maxCastPerTarget', 'cooldown': 'minCastInterval',
                  'crit': 'criticalHitProbability'}


def _check_still_says(spell):
    """True when NOT_A_SELF_BUFF excludes the spell; stops if its quote is gone."""
    quote = NOT_A_SELF_BUFF.get(spell.get('id'))
    if quote is None:
        return False
    text = spell.get('descriptionId') or ''
    if isinstance(text, dict):
        text = text.get('fr') or ''
    if quote.lower() not in str(text).lower():
        raise SystemExit(
            'spell %s no longer says %r; its buff was excluded on that '
            'sentence and the exclusion has to be decided again'
            % (spell.get('id'), quote))
    return True


def _description_of(spell):
    text = spell.get('descriptionId') or ''
    if isinstance(text, dict):
        text = text.get('fr') or ''
    return str(text)


def _screen_kept_buff(spell):
    """Stop the run if a kept buff's description names somebody else."""
    text = _description_of(spell)
    lowered = text.lower()
    named = [word for word in SOMEBODY_ELSE if word in lowered]
    if not named:
        return
    spell_id = spell.get('id')
    quote = BUFFS_THE_CASTER_TOO.get(spell_id)
    if quote is None:
        raise SystemExit(
            'touch spell %s (%s) keeps a characteristic buff and its own '
            'description names %s. Settle it in NOT_A_SELF_BUFF or in '
            'BUFFS_THE_CASTER_TOO before regenerating. Ankama wrote: %r'
            % (spell_id, spell.get('nameId'), '/'.join(named), text[:160]))
    if quote.lower() not in lowered:
        raise SystemExit(
            'touch spell %s no longer says %r; re-read it before trusting that '
            'the caster is among those it buffs' % (spell_id, quote))


def _says_best_element(level):
    """Does this grade carry Ankama's best-element row?"""
    for key in ('effects', 'criticalEffect'):
        for row in (level.get(key) or []):
            if isinstance(row, dict) and row.get('effectId') == BEST_ELEMENT_EFFECT:
                return True
    return False


# "a,P,F115": the caster's own summons of those monster ids
OWN_SUMMON_LETTERS = frozenset('aP')
MONSTER_ID_TOKEN = re.compile(r'^F\d+$')

# What a line dealt through one of the caster's own summons, at the start of the target's turn, waits for; the site reads this
THROUGH_OWN_SUMMON = 'own_summon_turn_begin'


def _on_own_summons(effect):
    """A cast row aimed only at the caster's own summons its mask names by monster id."""
    tokens = [token for token in str(effect.get('targetMask') or '').split(',') if token]
    letters = {token for token in tokens if len(token) == 1}
    return ('P' in letters and letters <= OWN_SUMMON_LETTERS
            and any(MONSTER_ID_TOKEN.match(token) for token in tokens))


def _late_codes(triggers):
    return tuple(sorted(code for code in str(triggers or '').split('|') if code and code != 'I'))


def _cast_chain_rows(rows, spells, spell_levels, through=False, path=(), seen=frozenset()):
    """(row, True behind a cast on own summons, trigger codes on the way) of each damage row the casts reach."""
    out = []
    for effect in rows or []:
        child = (spells or {}).get(str(effect.get('diceNum')))
        cast = (effect.get('diceNum'), effect.get('diceSide'))
        if effect.get('effectId') not in CASTS_A_SPELL or child is None or cast in seen:
            continue
        behind = through or _on_own_summons(effect)
        way = path + _late_codes(effect.get('triggers'))
        level = child_rank(child, int(effect.get('diceSide') or 0), spell_levels)
        # The critical rows of a cast spell stand for the normal ones it lacks
        landing = level.get('effects') or level.get('criticalEffect')
        for row in landing or []:
            if row.get('effectId') in DAMAGE_EFFECTS and not row.get('isPreview'):
                out.append((row, behind, way + _late_codes(row.get('triggers'))))
        out.extend(_cast_chain_rows(landing, spells, spell_levels, behind, way,
                                    seen | {cast}))
    return out


def _on_a_target_in_a_state(rows, line, spells, spell_levels):
    """{token: line} of the stronger hit a target in a state takes from the cast a preview line stands for."""
    rows = rows or []
    real = {DAMAGE_EFFECTS[row['effectId']] for row in rows
            if row.get('effectId') in DAMAGE_EFFECTS and not row.get('isPreview')}
    plain, held = {}, {}
    for row, behind, way in _cast_chain_rows(rows, spells, spell_levels):
        if behind or way:
            continue
        low = row.get('diceNum') or 0
        (held if _target_states(row) else plain).setdefault(DAMAGE_EFFECTS[row['effectId']], set()).add(
            (low, max(low, row.get('diceSide') or 0), None))
    return {token: max(faces, key=sum_of_line) for token, faces in held.items()
            if token in line and token not in real and line[token] in plain.get(token, ())
            and max(map(sum_of_line, faces)) > sum_of_line(line[token])}


def _paid_at_turn_end(rows, spells, spell_levels):
    """The tokens of the preview lines whose real rows all land when the turn ends."""
    rows = rows or []
    shown = {DAMAGE_EFFECTS[row['effectId']] for row in rows
             if row.get('effectId') in DAMAGE_EFFECTS and row.get('isPreview')}
    real = {DAMAGE_EFFECTS[row['effectId']] for row in rows
            if row.get('effectId') in DAMAGE_EFFECTS and not row.get('isPreview')}
    ways = {}
    for row, _behind, way in _cast_chain_rows(rows, spells, spell_levels):
        ways.setdefault(DAMAGE_EFFECTS[row['effectId']], set()).add(way)
    return {token for token in shown - real if ways.get(token) == {('TE',)}}


def _poison_of_a_state(spell, rows, spells, spell_levels):
    """{row token: line} of the damage an enemy takes each turn from the spell attached to a state the cast puts on it."""
    out = {}
    for effect in rows or []:
        child = (spells or {}).get(str(effect.get('diceNum'))) if effect.get('diceNum') else None
        if effect.get('effectId') != STATE_ON or child is None or effect.get('isPreview'):
            continue
        level = child_rank(child, int(effect.get('diceSide') or 0), spell_levels)
        hits = [row for row in level.get('effects') or level.get('criticalEffect') or []
                if row.get('effectId') in DAMAGE_EFFECTS and not row.get('isPreview')]
        if not hits:
            continue
        gates = {token for token in str(effect.get('targetMask') or '').split(',') if len(token) > 1}
        tokens = [STATE_POISON_TOKEN % DAMAGE_EFFECTS[row['effectId']] for row in hits]
        # Laid on an enemy out of the state only, so a recast lays it once: late_once
        if (_mask_letters(effect) != ENEMY_ONLY_MASK or gates != {'e%s' % effect.get('value')}
                or effect.get('triggers') != 'I' or effect.get('delay') or effect.get('random')
                or not effect.get('duration') or len(set(tokens)) != len(tokens) or set(tokens) & set(out)
                or any(row.get('triggers') != 'TB' or row.get('delay') or row.get('random')
                       or row.get('rawZone') != 'P' or not _ungated(row)
                       or 'A' not in _mask_letters(row) for row in hits)):
            raise SystemExit('touch spell %s puts on state %s, whose spell %s deals damage in a shape '
                             'no rule reads yet' % (spell.get('id'), effect.get('value'), child.get('id')))
        for token, row in zip(tokens, hits):
            low = row.get('diceNum') or 0
            out[token] = (low, max(low, row.get('diceSide') or 0), when_it_lands(row.get('triggers')))
    return out


def _buffs_of_an_enemy_hit(rows, spells, spell_levels):
    """{token: row} of the buffs a cast on any enemy it hits puts on the caster, the rows writing none of that token."""
    out = {}
    rows = rows or []
    own = {BUFF_EFFECTS[row['effectId']] for row in rows if row.get('effectId') in BUFF_EFFECTS}
    for effect in rows:
        child = (spells or {}).get(str(effect.get('diceNum')))
        if (effect.get('effectId') not in CASTS_A_SPELL or child is None or effect.get('isPreview')
                or effect.get('triggers') != 'I' or effect.get('delay') or effect.get('random')
                or not _ungated(effect) or _mask_letters(effect) != ENEMY_ONLY_MASK):
            continue
        level = child_rank(child, int(effect.get('diceSide') or 0), spell_levels)
        for row in level.get('effects') or []:
            token = BUFF_EFFECTS.get(row.get('effectId'))
            if (token is None or token in own or row.get('isPreview') or not row.get('duration')
                    or row.get('triggers') != 'I' or row.get('delay') or row.get('random')
                    or not _ungated(row) or 'C' not in _mask_letters(row)):
                continue
            out[token] = row
    return out


# The wait of a spell cast once a fight
ONCE_A_FIGHT = 63


def _never_overlaps(rank, rows):
    """True when the rank's counted buffs end before its next cast, or it has none."""
    ends = [row.get('duration') or 0 for row in rows]
    wait = rank.get('minCastInterval') or 0
    return wait >= ONCE_A_FIGHT or bool(ends and min(ends) >= 0 and wait >= max(ends)
                and (rank.get('maxCastPerTurn') or 0) <= 1
                and (rank.get('maxCastPerTarget') or 0) <= 1)


def _paid_through_own_summons(spell, rows, spells, spell_levels):
    """The tokens of the preview lines whose real rows all lie behind a cast on the caster's own summons."""
    rows = rows or []
    previews, real = {}, set()
    for row in rows:
        if row.get('effectId') in DAMAGE_EFFECTS:
            token = DAMAGE_EFFECTS[row['effectId']]
            if row.get('isPreview'):
                previews.setdefault(token, []).append(row)
            else:
                real.add(token)
    reached = _cast_chain_rows(rows, spells, spell_levels)
    tokens = set()
    for token in set(previews) - real:
        found = [(row, behind, way) for row, behind, way in reached
                 if DAMAGE_EFFECTS[row['effectId']] == token]
        if not found or not all(behind for _row, behind, _way in found):
            continue
        shown = [(row.get('diceNum'), row.get('diceSide')) for row in previews[token]]
        if len(shown) != 1 or any(
                way != ('TB',) or (row.get('diceNum'), row.get('diceSide')) != shown[0]
                for row, _behind, way in found):
            raise SystemExit('touch spell %s deals its %s line through its own summons in a shape '
                             'no rule reads yet' % (spell.get('id'), token))
        tokens.add(token)
    return tokens


# Spells whose named rows land beside the best-element hit, not as its faces
NAMED_ROWS_ALSO_LAND = {
    3218: 'Feu, Eau et Terre ainsi que',        # Foggernaut Embuscade
    7612: 'Air, Eau, Terre et dans le meilleur',  # Ecaflip Fanfaronnade
}


def _named_rows_also_land(spell):
    """True when Ankama's sentence says the named rows land with the best one."""
    quote = NAMED_ROWS_ALSO_LAND.get(spell.get('id'))
    if quote is None:
        return False
    text = spell.get('descriptionId') or ''
    if isinstance(text, dict):
        text = text.get('fr') or ''
    if quote.lower() not in str(text).lower():
        raise SystemExit(
            'touch spell %s no longer says %r, so nothing says its named '
            'elemental rows land beside the best-element hit. Re-read Ankama '
            'before regenerating. It now says: %r'
            % (spell.get('id'), quote, str(text)[:200]))
    return True


def emit_aggregates(best_element, elements, spell=None):
    """One group per row when the rows are alternatives, else None."""
    if not best_element or len(elements) < 2:
        return None
    beside = [index for index, token in enumerate(elements)
              if token in {BESIDE_TOKEN % name for name in BEST_ELEMENT_TOKENS}]
    if beside:
        return [(BEST_ELEMENT_LABEL if index == beside[0] else '', [index]) for index in beside]
    if any(str(token).startswith('buff_') for token in elements):
        return None
    return [(BEST_ELEMENT_LABEL if index == 0 else '', [index])
            for index in range(len(elements))]


def _one_element_at_random(elements, ranks):
    """One group per element when every row of every rank is one face of an even draw, else None."""
    books = [rank[key] for rank in ranks for key in ('effects', 'criticalEffect') if rank.get(key)]
    if len(elements) < 2 or not books or any(
            len(rows) != len(elements) or {row.get('random') for row in rows} != {100 // len(rows)} for rows in books):
        return None
    return [(RANDOM_ELEMENT_LABEL if index == 0 else '', [index]) for index in range(len(elements))]


# Rows acting on the spell's own later casts: 293 raises its base damage, 2985 its AP cost, by value
OWN_DAMAGE_BOOST = 293
OWN_AP_COST_BOOST = 2985

# Spells whose damage grows with each cast of the turn, with the fragment that says so
DAMAGE_GROWS_EACH_CAST = {
    12439: 'qui augmentent pour chaque lancer durant le m\u00eame tour',   # Cra, Fleche Harcelante
}

# Spells whose AP cost grows with each cast of the turn, with the fragment that says so
AP_COST_GROWS_EACH_CAST = {
    12439: 'le co\u00fbt en PA du sort augmente \u00e0 chaque lancer',   # Cra, Fleche Harcelante
}

# Spells whose cast boosts their casts of the next turns through a spell it casts, with the fragment
BOOSTS_ITS_NEXT_TURNS = {
    8119: 'augment\u00e9s apr\u00e8s chaque lancer (cumul maximum de 2)',   # Iop, Colere de Iop
}

# (delay, duration, max stack) of that boost: it waits a turn, lasts 3 and stacks twice
NEXT_TURNS_BOOST = (1, 3, 2)

# What the copy raised by one, then two, stacked boosts waits for; the site reads these
NEXT_TURNS_COPIES = ('later_cast_within_3_turns', 'cast_after_two_casts')


def _own_rows(rows, effect_id, spell_id):
    """Indices of the rows acting on the spell itself, the tooltip's own copies left out."""
    return [index for index, row in enumerate(rows or [])
            if row.get('effectId') == effect_id and row.get('diceNum') == spell_id
            and not row.get('isPreview')]


def _for_the_turn(row):
    """A row the cast puts on its caster until the turn ends."""
    value = row.get('value')
    return (row.get('targetMask') == 'C' and row.get('triggers') == 'I' and not row.get('delay')
            and row.get('duration') == 1 and not row.get('random')
            and isinstance(value, int) and value > 0)


def _recast_this_turn(ranks):
    return any(rank.get('maxCastPerTurn') != 1 and rank.get('maxCastPerTarget') != 1
               for rank in ranks)


def _step_per_cast(spell, ranks, effect_id, listed, after_the_hit=False):
    """Each rank's step a cast adds to the spell's next casts of the turn, None for an unlisted spell."""
    spell_id = spell.get('id')
    quote = listed.get(spell_id)
    if quote is None:
        for rank in ranks:
            for key in ('effects', 'criticalEffect'):
                rows = rank.get(key) or []
                for index in _own_rows(rows, effect_id, spell_id):
                    if (not rows[index].get('delay') and rows[index].get('duration')
                            and _recast_this_turn(ranks)):
                        raise SystemExit(
                            'touch spell %s: its effect %s rows raise its next casts of the '
                            'turn and no rule reads them yet' % (spell_id, effect_id))
        return None
    if quote.lower() not in _description_of(spell).lower():
        raise SystemExit('touch spell %s no longer says %r; its casts of the turn were made '
                         'to grow on that sentence' % (spell_id, quote))
    steps = []
    for rank in ranks:
        values = set()
        casts = int(rank.get('maxCastPerTurn') or 0)
        cap = int(rank.get('maxStack') or 0)
        for key in ('effects', 'criticalEffect'):
            rows = rank.get(key) or []
            own = _own_rows(rows, effect_id, spell_id)
            hits = [index for index, row in enumerate(rows)
                    if row.get('effectId') in DAMAGE_EFFECTS]
            if (len(own) != 1 or not _for_the_turn(rows[own[0]]) or casts < 2
                    or 0 < cap < casts - 1
                    or (after_the_hit and (not hits or own[0] < max(hits)))):
                values.add(None)
            else:
                values.add(rows[own[0]]['value'])
        steps.append(values.pop() if len(values) == 1 else None)
    if not steps or None in steps:
        raise SystemExit('touch spell %s: its rows no longer raise each of its next casts of '
                         'the turn by one step' % spell_id)
    return steps


def _raised_ranges(ranges, steps, times):
    """Each rank's 'min-max' raised by `times` of its step."""
    out = []
    for literal, step in zip(ranges, steps):
        low, high = (int(part) for part in literal.split('-'))
        out.append('%d-%d' % (low + times * step, high + times * step))
    return out


def _one_plain_row(entry):
    return (len(entry['elements']) == 1 and not entry['aggregates']
            and not entry['conditional'] and not entry['delayed']
            and entry['delayed_crit'] is None
            and '0-0' not in entry['non_crit_ranges'][0] + entry['crit_ranges'][0])


def _turn_ladder(entry, steps, ranks):
    """The entry with one Stack group per cast of the turn, each raised by one more step."""
    casts = {int(rank.get('maxCastPerTurn') or 0) for rank in ranks}
    if not _one_plain_row(entry) or len(casts) != 1:
        raise SystemExit('touch spell %s: its casts of the turn grow on a hit that is not '
                         'its one row' % entry['id'])
    count = casts.pop()
    return dict(entry,
                elements=[entry['elements'][0]] * count,
                non_crit_ranges=[_raised_ranges(entry['non_crit_ranges'][0], steps, stack)
                                 for stack in range(count)],
                crit_ranges=[_raised_ranges(entry['crit_ranges'][0], steps, stack)
                             for stack in range(count)],
                aggregates=[('Stack %d' % stack, [stack]) for stack in range(count)],
                stacks_on_recast=True)


def _next_turns_boost(spell, ranks, spells, spell_levels):
    """Each rank's boost a cast leaves on the spell's casts of its next turns, None for an unlisted spell."""
    spell_id = spell.get('id')
    quote = BOOSTS_ITS_NEXT_TURNS.get(spell_id)
    if quote is None:
        return None
    if quote.lower() not in _description_of(spell).lower():
        raise SystemExit('touch spell %s no longer says %r; its casts of the next turns were '
                         'boosted on that sentence' % (spell_id, quote))
    boosts = []
    for rank in ranks:
        values = set() if rank.get('maxCastPerTurn') == 1 else {None}
        for key in ('effects', 'criticalEffect'):
            rows = rank.get(key) or []
            cast = [row for row in rows if row.get('effectId') in CASTS_A_SPELL]
            child = ((spells or {}).get(str(cast[0].get('diceNum')))
                     if len(cast) == 1 and not cast[0].get('delay')
                     and cast[0].get('triggers') == 'I' else None)
            level = (child_rank(child, int(cast[0].get('diceSide') or 0), spell_levels)
                     if child else {})
            boost = level.get('effects') or []
            if (_own_rows(rows, OWN_DAMAGE_BOOST, spell_id) or level.get('criticalEffect')
                    or len(boost) != 1 or boost[0].get('effectId') != OWN_DAMAGE_BOOST
                    or boost[0].get('diceNum') != spell_id or boost[0].get('isPreview')
                    or boost[0].get('targetMask') != 'C' or boost[0].get('triggers') != 'I'
                    or boost[0].get('random') or not isinstance(boost[0].get('value'), int)
                    or boost[0]['value'] <= 0
                    or (boost[0].get('delay'), boost[0].get('duration'),
                        level.get('maxStack')) != NEXT_TURNS_BOOST):
                values.add(None)
            else:
                values.add(boost[0]['value'])
        boosts.append(values.pop() if len(values) == 1 else None)
    if not boosts or None in boosts:
        raise SystemExit('touch spell %s: its rows no longer leave one boost of its casts on '
                         'its next turns' % spell_id)
    return boosts


def _next_turns_copies(entry, boosts):
    """The entry with one held copy of its hit per stacked boost, each waiting for its later cast."""
    if not _one_plain_row(entry):
        raise SystemExit('touch spell %s: its boosted later casts raise a hit that is not '
                         'its one row' % entry['id'])
    elements = list(entry['elements'])
    non_crit, crit = list(entry['non_crit_ranges']), list(entry['crit_ranges'])
    conditional = {}
    for times, trigger in enumerate(NEXT_TURNS_COPIES, 1):
        elements.append(entry['elements'][0])
        non_crit.append(_raised_ranges(entry['non_crit_ranges'][0], boosts, times))
        crit.append(_raised_ranges(entry['crit_ranges'][0], boosts, times))
        conditional[len(elements) - 1] = trigger
    return dict(entry, elements=elements, non_crit_ranges=non_crit, crit_ranges=crit,
                conditional=conditional)


def grown_by_its_casts(spell, ranks, entry, spells=None, spell_levels=None):
    """The entry once the boosts its casts leave on its next casts are read."""
    damage_steps = _step_per_cast(spell, ranks, OWN_DAMAGE_BOOST, DAMAGE_GROWS_EACH_CAST,
                                  after_the_hit=True)
    ap_steps = _step_per_cast(spell, ranks, OWN_AP_COST_BOOST, AP_COST_GROWS_EACH_CAST)
    boosts = _next_turns_boost(spell, ranks, spells, spell_levels or {})
    if damage_steps:
        entry = _turn_ladder(entry, damage_steps, ranks)
    if ap_steps:
        entry = dict(entry, casting=dict(entry['casting'] or {}, ap_growth=ap_steps))
    if boosts:
        entry = _next_turns_copies(entry, boosts)
    return entry


# "f4033": not that monster; "V100": less than all of its life, so a target there is something to heal
NO_CONDITION_ON_A_HEAL = re.compile(r'^(?:\w|#\w|f\d+|V100)$')


def _asks(row):
    """The tokens of a row's mask that make it wait for something."""
    return frozenset(token for token in str(row.get('targetMask') or '').split(',')
                     if token and (token == 'T' or not NO_CONDITION_ON_A_HEAL.match(token)))


def _heal_lines(rows):
    """[(token, (min, max), what its mask asks, preview or not)] of the heals one cast lands at once."""
    lines = []
    for row in rows or []:
        if row.get('effectId') not in HEAL_EFFECTS or row.get('delay') or row.get('triggers') != 'I':
            continue
        low = row.get('diceNum') or 0
        lines.append((HEAL_TOKEN % HEAL_EFFECTS[row['effectId']], (low, max(low, row.get('diceSide') or 0)),
                      _asks(row), bool(row.get('isPreview'))))
    return lines


def _whatever_the_state(lines):
    """{token: line} of the heals no condition holds, or that both faces of one state give alike."""
    out = {}
    for token, line, asks, _preview in lines:
        other_face = frozenset(part.replace('E', '#').replace('e', 'E').replace('#', 'e') for part in asks)
        if not asks or (len(asks) == 1 and other_face != asks
                        and (token, line, other_face) in {entry[:3] for entry in lines}):
            if out.setdefault(token, line) != line:
                raise SystemExit('a touch cast lands two different heals of one element; that shape has no rule yet')
    return out


def heals_of(rows, spells, spell_levels):
    """{token: line} of the heals every cast lands, a preview line only when a spell the cast always sets off lands it."""
    lines = _heal_lines(rows)
    out = _whatever_the_state([line for line in lines if not line[3]])
    promised = {(token, line) for token, line, asks, preview in lines if preview and not asks}
    for row in rows or [] if promised else ():
        child = (spells or {}).get(str(row.get('diceNum'))) if row.get('effectId') == CAST_EFFECT else None
        if not child or row.get('delay') or _asks(row):
            continue
        cast = child_rank(child, int(row.get('diceSide') or 0), spell_levels)
        for token, line in _whatever_the_state(
                _heal_lines(cast.get('effects') or cast.get('criticalEffect'))).items():
            if (token, line) in promised:
                out.setdefault(token, line)
    return out


def life_steals(entry, ranks):
    """Which rows of an entry steal life: the ones only a steal effect writes, whatever the rank."""
    written = [{} for _rank in ranks]
    for by_line, rank in zip(written, ranks):
        for row in rank.get('effects') or []:
            element = DAMAGE_EFFECTS.get(row.get('effectId'))
            if element and not _summons_only(row):
                low = row.get('diceNum') or 0
                line = '%d-%d' % (low, max(low, row.get('diceSide') or 0))
                by_line.setdefault((element, line), set()).add(row['effectId'])
    out = []
    for index, token in enumerate(entry['elements']):
        repeated = REPEATED_HIT.match(str(token))
        element = repeated.group(1) if repeated else token
        behind = [by_line.get((element, line)) for by_line, line
                  in zip(written, entry['non_crit_ranges'][index]) if line != '0-0']
        out.append(str(token).startswith(STEAL_TOKEN % '')
                   or bool(behind) and all(ids and ids <= STEAL_EFFECTS for ids in behind))
    return out


def with_its_heals(entry, ranks, spells, spell_levels):
    """The entry with the heals of its casts after its other rows, or None when it has no row at all."""
    normal, critical = ([heals_of(rank.get(key), spells, spell_levels) for rank in ranks]
                        for key in ('effects', 'criticalEffect'))
    tokens = sorted({token for level in normal for token in level})
    if not tokens:
        return entry if entry['elements'] else None
    first = len(entry['elements'])
    entry = dict(entry, elements=entry['elements'] + tokens)
    plain = [['%d-%d' % level.get(token, (0, 0)) for level in normal] for token in tokens]
    entry['non_crit_ranges'] = entry['non_crit_ranges'] + plain
    if entry['crit_ranges'] is not None:
        entry['crit_ranges'] = entry['crit_ranges'] + [
            ['%d-%d' % (level.get(token) or usual.get(token, (0, 0))) for level, usual in zip(critical, normal)]
            for token in tokens]
    if entry['aggregates']:
        entry['aggregates'] = list(entry['aggregates']) + [('', list(range(first, first + len(tokens))))]
    return entry


def _face_out_of_the_caster_state(row, rows):
    """The row of the same mask for a caster out of the one state this row needs, or None."""
    mask = str(row.get('targetMask') or '')
    states = _caster_states(row)
    if len(states) != 1:
        return None
    other = mask.replace('*E%s' % min(states), '*e%s' % min(states))
    return next((face for face in rows if face.get('targetMask') == other
                 and bool(face.get('isPreview')) == bool(row.get('isPreview'))
                 and face.get('triggers') == row.get('triggers')
                 and DAMAGE_EFFECTS.get(face.get('effectId')) == DAMAGE_EFFECTS[row['effectId']]), None)


def _spares_its_centre(row):
    zone = str(row.get('rawZone') or 'P').split(',')
    return len(zone) > 1 and zone[1] != '0'


def held_rows_of(rows, spells, spell_levels, assumed=frozenset()):
    """{(wait, token): line} of the hits a cast lands for a caster in a state, on the others in a state, or on a poison."""
    def cast_by(row):
        child = (spells or {}).get(str(row.get('diceNum')))
        if row.get('effectId') != CAST_EFFECT or child is None or row.get('delay') or row.get('isPreview'):
            return []
        rank = child_rank(child, int(row.get('diceSide') or 0), spell_levels)
        return rank.get('effects') or rank.get('criticalEffect') or []

    def hits(found):
        return [row for row in found or [] if row.get('effectId') in DAMAGE_EFFECTS and row.get('triggers') == 'I'
                and not row.get('delay') and not row.get('random')]

    def line_of(row):
        low = row.get('diceNum') or 0
        return low, max(low, row.get('diceSide') or 0)

    out = {}

    def hold(when, row):
        token = DAMAGE_EFFECTS[row['effectId']]
        key = when, STEAL_TOKEN % token if row['effectId'] in STEAL_EFFECTS else token
        if out.setdefault(key, line_of(row)) != line_of(row):
            raise SystemExit('a touch cast holds two different hits of one element behind one wait; '
                             'that shape has no rule yet')

    always = [row for cast in rows or [] if cast.get('triggers') == 'I' and _ungated(cast) for row in cast_by(cast)]
    for found in (rows or [], always):
        for row in hits(found):
            if _caster_states(row) & assumed:
                continue
            face = _face_out_of_the_caster_state(row, found)
            if face is not None and (line_of(face), face['effectId']) != (line_of(row), row['effectId']):
                hold(CASTER_STATE_COPY, row)
    for cast in rows or []:
        states = _target_states(cast)
        if states and cast.get('triggers') == 'I':
            for row in hits(cast_by(cast)):
                if _target_states(row) == states and _spares_its_centre(row) and not row.get('isPreview'):
                    hold(OTHERS_IN_THE_STATE, row)
        elif set(str(cast.get('triggers')).split('|')) == POISON_TRIGGERS and _ungated(cast):
            for row in hits(cast_by(cast)):
                if not row.get('isPreview'):
                    hold(POISON_SUFFERED, row)
    return out


def with_its_held_rows(entry, ranks, spells, spell_levels, assumed=frozenset()):
    """The entry with the hits held_rows_of reads after its other rows, each shown under its wait."""
    if entry is None:
        return None
    normal, critical = ([held_rows_of(rank.get(key), spells, spell_levels, assumed) for rank in ranks]
                        for key in ('effects', 'criticalEffect'))
    keys = list(dict.fromkeys(key for level in normal for key in level))
    if not keys:
        return entry
    first = len(entry['elements'])
    entry = dict(entry, elements=entry['elements'] + [token for _when, token in keys],
                 conditional=dict(entry['conditional'] or {}))
    entry['non_crit_ranges'] = entry['non_crit_ranges'] + [
        ['%d-%d' % level.get(key, (0, 0)) for level in normal] for key in keys]
    if entry['crit_ranges'] is not None:
        entry['crit_ranges'] = entry['crit_ranges'] + [
            ['%d-%d' % (level.get(key) or usual.get(key, (0, 0))) for level, usual in zip(critical, normal)]
            for key in keys]
    for index, (when, _token) in enumerate(keys, first):
        entry['conditional'][index] = when
    if entry['aggregates']:
        entry['aggregates'] = list(entry['aggregates']) + [('', [first + at]) for at in range(len(keys))]
    return entry


def decode_spell(spell, spell_levels, spells=None, bombs=None, assumed=frozenset()):
    """Touch spell -> damage-spell dict (buff-only spells kept), or None if no row."""
    per_nc, per_cr, levels_req, elements, stacks = [], [], [], [], []
    ally_nc, ally_cr = [], []
    state_nc, state_cr = [], []
    casting_levels = []
    ranks = []
    best_element = False
    # {(effect id, child id): {rank index: grade}} of the things the spell places
    placements, gated = {}, set()
    # True when the only damage is the best-element row
    beside = _named_rows_also_land(spell)
    lire_le_meilleur = beside or _best_element_is_the_whole_hit(spell)
    for lid in (spell.get('spellLevels') or []):
        lv = spell_levels.get(str(lid))
        if not lv:
            continue
        ranks.append(lv)
        best_element = best_element or _says_best_element(lv)
        for effect in lv.get('effects') or []:
            child = placed_child(effect, spells, bombs)
            if child is None:
                continue
            key = (effect.get('effectId'), child[0])
            placements.setdefault(key, {}).setdefault(len(per_nc), child[1])
            if STATE_IN_TARGET_MASK.findall(str(effect.get('targetMask') or '')):
                gated.add(key)
        ally_nc.append({})
        ally_cr.append({})
        state_nc.append({})
        state_cr.append({})
        _check_triggers(spell, lv)
        self_cast = not lv.get('range')
        nc = collect_damage(lv.get('effects'), lire_le_meilleur, ally_nc[-1], state_nc[-1],
                            self_cast, beside, assumed)
        cr = collect_damage(lv.get('criticalEffect'), lire_le_meilleur,
                            ally_cr[-1], state_cr[-1], self_cast, beside, assumed)
        # A critical hit alone never counts as the caster's buff
        cr = {token: line for token, line in cr.items()
              if token in nc or token not in FIXED_BUFF_EFFECTS.values()}
        for key, line in (('effects', nc), ('criticalEffect', cr)) if cr else (('effects', nc),):
            for token, row in _buffs_of_an_enemy_hit(lv.get(key), spells, spell_levels).items():
                low = row.get('diceNum') or 0
                line.setdefault(token, (low, max(low, row.get('diceSide') or 0), None))
        for key, line, held in (('effects', nc, state_nc[-1]), ('criticalEffect', cr, state_cr[-1])):
            held.update(_on_a_target_in_a_state(lv.get(key), line, spells, spell_levels))
        for key, line in (('effects', nc), ('criticalEffect', cr)):
            for token in _paid_through_own_summons(spell, lv.get(key), spells, spell_levels):
                line[token] = line[token][:2] + (THROUGH_OWN_SUMMON,)
            for token in _paid_at_turn_end(lv.get(key), spells, spell_levels):
                line[token] = line[token][:2] + (DELAYED_TRIGGERS['TE'],)
            line.update(_poison_of_a_state(spell, lv.get(key), spells, spell_levels))
            if _says(spell, CASTER_GETS_IT_NEXT_TURN):
                line.update({token: value[:2] + (NEXT_TURN_BUFF,) for token, value in line.items()
                             if token.startswith('buff_')})
        if cr and _repeated_hits(nc) != _repeated_hits(cr):
            raise SystemExit('touch spell %s lands a row twice on one kind of hit only; that '
                             'shape has no rule yet' % spell.get('id'))
        if _check_still_says(spell):
            # The buff goes to someone else, keep only the damage
            nc = {k: v for k, v in nc.items() if not k.startswith('buff_')}
            cr = {k: v for k, v in cr.items() if not k.startswith('buff_')}
        per_nc.append(nc)
        per_cr.append(cr)
        levels_req.append(max(1, int(lv.get('minPlayerLevel') or 1)))
        try:
            stack = int(lv.get('maxStack') or 0)
        except (TypeError, ValueError):
            stack = 0
        buffs = [effect for effect in lv.get('effects') or []
                 if BUFF_EFFECTS.get(effect.get('effectId')) in nc and not effect.get('isPreview')]
        buffs.extend(_buffs_of_an_enemy_hit(lv.get('effects'), spells, spell_levels).values())
        if stack > 1 and not _never_overlaps(lv, buffs):
            stacks.append(stack)
        level_casting = {}
        for key, field in CASTING_FIELDS.items():
            try:
                level_casting[key] = int(lv.get(field) or 0)
            except (TypeError, ValueError):
                level_casting[key] = 0
        casting_levels.append(level_casting)
        for elem in list(nc) + list(cr):
            if elem not in elements:
                elements.append(elem)
    blocks = placed_blocks(
        {key: [grades.get(index) for index in range(len(per_nc))]
         for key, grades in placements.items()},
        gated, spells, spell_levels)
    if not elements and not blocks and not any(
            heals_of(rank.get('effects'), spells, spell_levels) for rank in ranks):
        return None

    def when_by_row(per_level):
        """{row index: moment}, and only when every rank that has it agrees."""
        late = {}
        for index, elem in enumerate(elements):
            moments = {level[elem][2] for level in per_level if elem in level}
            if len(moments) == 1:
                moment = moments.pop()
                if moment:
                    late[index] = moment
        return late

    def rows_of(per_nc_levels, per_cr_levels, elem):
        """The ladder of one row, a crit rank falling back on the plain one."""
        nc_row, cr_row = [], []
        for i in range(len(per_nc_levels)):
            n = per_nc_levels[i].get(elem)
            c = per_cr_levels[i].get(elem) or n
            nc_row.append('%d-%d' % (n[0], n[1]) if n else '0-0')
            cr_row.append('%d-%d' % (c[0], c[1]) if c else '0-0')
        return nc_row, cr_row

    non_crit, crit = [], []
    for elem in elements:
        nc_row, cr_row = rows_of(per_nc, per_cr, elem)
        non_crit.append(nc_row)
        crit.append(cr_row)
    if best_element and _repeated_hits(elements):
        raise SystemExit('touch spell %s lands a row twice beside a best-element hit; that '
                         'shape has no rule yet' % spell.get('id'))
    # Rows that are alternatives, not a sum. See emit_aggregates.
    aggregates = emit_aggregates(best_element, elements, spell) or _one_element_at_random(elements, ranks)
    for elem in elements:
        moments = {level[elem][2] for level in per_nc + per_cr if elem in level}
        if len(moments) > 1 and moments & WAITING_MOMENTS:
            raise SystemExit('touch spell %s waits for something on some ranks or hits only; '
                             'that shape has no rule yet' % spell.get('id'))
    delayed = when_by_row(per_nc)
    delayed_crit = when_by_row(per_cr)
    waiting_buffs = {index: moment for index, moment in delayed.items()
                     if str(elements[index]).startswith('buff_')}
    for index in waiting_buffs:
        delayed.pop(index)
        delayed_crit.pop(index, None)
    conditional = _waits_apart(spell, elements, per_cr, delayed, delayed_crit)
    if delayed_crit == delayed:
        delayed_crit = None
    ally_tokens = []
    for level in ally_nc + ally_cr:
        for token in level:
            if token not in ally_tokens:
                ally_tokens.append(token)
    if ally_tokens and (aggregates or blocks):
        raise SystemExit(
            'touch spell %s has a line only allies take beside a grouped or '
            'placed hit; that shape has no rule yet' % spell.get('id'))
    for token in ally_tokens:
        nc_row, cr_row = rows_of(ally_nc, ally_cr, token)
        non_crit.append(nc_row)
        crit.append(cr_row)
        elements.append(token)
        conditional[len(elements) - 1] = 'on_ally'
    state_tokens = []
    for level in state_nc + state_cr:
        for token in level:
            if token not in state_tokens:
                state_tokens.append(token)
    if state_tokens and (aggregates or blocks or ally_tokens):
        raise SystemExit(
            'touch spell %s has a line only a target in a state takes beside a grouped, '
            'placed or ally-only hit; that shape has no rule yet' % spell.get('id'))
    for token in state_tokens:
        if any((token in nc_level) != (token in cr_level)
               or (nc_level.get(token) or (0, 0, None))[2]
               or (cr_level.get(token) or (0, 0, None))[2]
               for nc_level, cr_level in zip(state_nc, state_cr)):
            raise SystemExit(
                'touch spell %s: its line on a target in a state is stronger on one kind of hit '
                'only, or lands later; that shape has no rule yet' % spell.get('id'))
        nc_row, cr_row = rows_of(state_nc, state_cr, token)
        non_crit.append(nc_row)
        crit.append(cr_row)
        elements.append(token)
        conditional[len(elements) - 1] = TARGET_STATE_COPY
    if blocks:
        # The placed things' rows after the spell's own, each block a labelled group
        aggregates = _own_groups(aggregates, elements)
    for block in blocks:
        start = len(elements)
        for token in block['tokens']:
            nc_row, cr_row = rows_of(block['per_nc'], block['per_cr'], token)
            non_crit.append(nc_row)
            crit.append(cr_row)
            elements.append(token)
        indices = list(range(start, len(elements)))
        aggregates.append((PLACED_LABELS[block['kind']], indices))
        for index in indices:
            if block['when'] in PLACED_WAITS or block['when'] == TARGET_STATE_COPY:
                conditional[index] = block['when']
            else:
                delayed[index] = block['when']
                if delayed_crit is not None:
                    delayed_crit[index] = block['when']
    entry = {
        'id': spell['id'],
        'name': spell.get('nameId') or '',
        'levels_req': levels_req,
        'elements': elements,
        'non_crit_ranges': non_crit,
        'crit_ranges': crit,
        'aggregates': aggregates,
        # maxStack in the game data: the buff can accumulate.
        'stacks': max(stacks) if stacks else None,
        # A cast limit of 0 means no limit, so all-zero keys are dropped.
        'casting': {key: [level[key] for level in casting_levels]
                    for key in CASTING_FIELDS
                    if any(level[key] for level in casting_levels)} or None,
        'conditional': conditional or None,
        'delayed': delayed or None,
        'delayed_crit': delayed_crit,
        'waiting_buffs': waiting_buffs or None,
        'late_once': any(str(token).startswith(STATE_POISON_TOKEN % '') for token in elements),
    }
    if entry['late_once'] and (aggregates or set(delayed) != {
            index for index, token in enumerate(elements)
            if str(token).startswith(STATE_POISON_TOKEN % '')}):
        raise SystemExit('touch spell %s lays the poison of a state beside a grouped or another late '
                         'hit; that shape has no rule yet' % spell.get('id'))
    entry = with_its_heals(grown_by_its_casts(spell, ranks, entry, spells, spell_levels),
                           ranks, spells, spell_levels)
    entry = with_its_held_rows(entry, ranks, spells, spell_levels, assumed)
    if entry and _never_crits(ranks) and entry['crit_ranges'] == entry['non_crit_ranges']:
        entry = dict(entry, crit_ranges=None, delayed_crit=None)
    return dict(entry, steals=life_steals(entry, ranks)) if entry else None


def _never_crits(ranks):
    """No critical row and a 0 critical rate on every rank: the game says twice it never lands one."""
    return not any(rank.get('criticalEffect') or int(rank.get('criticalHitProbability') or 0)
                   for rank in ranks)


# The moments a row waits for instead of landing, on the cast or later
WAITING_MOMENTS = frozenset(CONDITIONAL_TRIGGERS.values()) | {THROUGH_OWN_SUMMON}


def _waits_apart(spell, elements, per_cr, delayed, delayed_crit):
    """{row index: what it waits for} of the rows on a conditional trigger, taken out of both late maps."""
    waiting = WAITING_MOMENTS
    conditional = {index: moment for index, moment in delayed.items() if moment in waiting}
    critical = {index: moment for index, moment in delayed_crit.items() if moment in waiting}
    if set(critical) - set(conditional) or any(
            critical.get(index) != moment for index, moment in conditional.items()
            if any(elements[index] in level for level in per_cr)):
        raise SystemExit('touch spell %s waits for a trigger on one kind of hit only; that '
                         'shape has no rule yet' % spell.get('id'))
    for index in conditional:
        delayed.pop(index)
        delayed_crit.pop(index, None)
    return conditional


# Caster states: 950 puts the state in value on the row's targets, 951 takes it off
STATE_ON, STATE_OFF = 950, 951
CASTER_STATE_KEYS = ('needs', 'forbids', 'gives', 'takes', 'flips')
# Masks of a state row that lands on the caster: the cast itself, or the ally mask a late rank swaps in
CASTER_STATE_MASKS = ({'C'}, {'c', 'a'})


def states_without_weapon(states):
    """The states whose bearer can swing no weapon."""
    return frozenset(int(state) for state, record in states.items() if record.get('preventsFight'))


def _caster_state_rows(rows, barred=frozenset()):
    """(effect id, state, row) of the rows putting a state on or off the caster, and of those that can put a barred one on its allies."""
    return [(row.get('effectId'), row.get('value'), row) for row in rows or []
            if row.get('effectId') in (STATE_ON, STATE_OFF)
            and _mask_letters(row) & ({'C', 'c', 'a'} if row.get('value') in barred else {'C', 'c'})]


def _plain_state_row(effect_id, state, row):
    """True for a row that puts its state on or off the caster on the cast, gated on that state only."""
    gates = {token for token in str(row.get('targetMask') or '').split(',') if len(token) > 1}
    allowed = {('e%d' if effect_id == STATE_ON else 'E%d') % state}
    return (_mask_letters(row) in CASTER_STATE_MASKS and gates <= allowed and row.get('triggers') == 'I'
            and not row.get('isPreview') and not row.get('delay') and not row.get('random')
            and (effect_id == STATE_OFF or row.get('duration')))


def _moved_states(spell_id, rank, tracked, barred=frozenset(), loose=frozenset()):
    """(gives, takes, flips) of one rank among the tracked states, those of loose given as soon as a row can."""
    moved = []
    for key in ('effects', 'criticalEffect'):
        gives, takes, tests = set(), set(), set()
        for effect_id, state, row in _caster_state_rows(rank.get(key), barred):
            if state not in tracked:
                continue
            tests |= {token for token in str(row.get('targetMask')).split(',')
                      if token in ('e%d' % state, 'E%d' % state)}
            plain = _plain_state_row(effect_id, state, row)
            if not plain and state in loose:
                if effect_id == STATE_ON and not row.get('isPreview'):
                    gives.add(state)
                continue
            if not plain:
                raise SystemExit('touch spell %s moves caster state %s through a row no rule '
                                 'reads yet' % (spell_id, state))
            (gives if effect_id == STATE_ON else takes).add(state)
        flips = {state for state in gives & takes if {'e%d' % state, 'E%d' % state} <= tests}
        if key == 'effects' or rank.get(key):
            moved.append((gives - flips, takes - flips, flips))
    if len({tuple(map(frozenset, found)) for found in moved}) > 1:
        raise SystemExit('touch spell %s moves a caster state on one kind of hit only' % spell_id)
    return moved[0]


def _check_cast_states(rank, spell_id, tracked, spells, spell_levels, seen=frozenset(), barred=frozenset()):
    """Stop if a spell the rank casts moves a tracked caster state, which no rule reads."""
    for key in ('effects', 'criticalEffect'):
        for effect in rank.get(key) or []:
            child = (spells or {}).get(str(effect.get('diceNum')))
            cast = (effect.get('diceNum'), effect.get('diceSide'))
            if effect.get('effectId') not in CASTS_A_SPELL or child is None or cast in seen:
                continue
            child_level = child_rank(child, int(effect.get('diceSide') or 0), spell_levels)
            for row_key in ('effects', 'criticalEffect'):
                if any(state in tracked
                       for _id, state, _row in _caster_state_rows(child_level.get(row_key), barred)):
                    raise SystemExit('touch spell %s casts %s, which moves a caster state the '
                                     'class spells need or forbid' % (spell_id, child.get('id')))
            _check_cast_states(child_level, spell_id, tracked, spells, spell_levels, seen | {cast}, barred)


def _ranks_of(raw_spells, spell_levels):
    return [[spell_levels[str(lid)] for lid in raw.get('spellLevels') or []
             if spell_levels.get(str(lid))] for raw in raw_spells]


def asked_states(raw_spells, spell_levels):
    return {state for ranks in _ranks_of(raw_spells, spell_levels) for rank in ranks
            for key in ('statesRequired', 'statesForbidden') for state in rank.get(key) or []}


def tracked_caster_states(raw_spells, spell_levels, barred=frozenset()):
    """The caster states these spells move and either gate on or leave no weapon in."""
    moved = {state for ranks in _ranks_of(raw_spells, spell_levels) for rank in ranks
             for key in ('effects', 'criticalEffect')
             for _id, state, _row in _caster_state_rows(rank.get(key), barred)}
    return moved & (asked_states(raw_spells, spell_levels) | barred)


def add_caster_states(entries, raw_spells, spells, spell_levels, class_spells=None, barred=frozenset()):
    """Give each entry, per rank, the caster states it needs, forbids, gives, takes and flips among those its class moves."""
    ranks_of = _ranks_of(raw_spells, spell_levels)
    class_spells = raw_spells if class_spells is None else class_spells
    tracked = tracked_caster_states(class_spells, spell_levels, barred)
    loose = barred - asked_states(class_spells, spell_levels)
    for entry, raw, ranks in zip(entries, raw_spells, ranks_of):
        per = {key: [] for key in CASTER_STATE_KEYS}
        for rank in ranks:
            needs = set(rank.get('statesRequired') or [])
            if needs - tracked:
                raise SystemExit('touch spell %s needs caster state %s, which no damage spell of '
                                 'its class puts on' % (raw.get('id'), sorted(needs - tracked)))
            gives, takes, flips = _moved_states(raw.get('id'), rank, tracked, barred, loose)
            _check_cast_states(rank, raw.get('id'), tracked, spells, spell_levels, barred=barred)
            per['needs'].append(sorted(needs))
            per['forbids'].append(sorted(set(rank.get('statesForbidden') or []) & tracked))
            per['gives'].append(sorted(gives))
            per['takes'].append(sorted(takes))
            per['flips'].append(sorted(flips))
        states = {key: lists for key, lists in per.items() if any(lists)}
        if states:
            entry['caster_states'] = states


# "Increases final damage inflicted by #1%", the percent in value
FINAL_DAMAGE_EFFECT = 1171


def state_buff(state, child, child_level):
    """{stat: value} the spell attached to a caster state lends the turn it is put on, {} when it lends no damage."""
    buffs = {}
    for row in child_level.get('effects') or []:
        if row.get('effectId') not in BUFF_EFFECTS and row.get('effectId') != FINAL_DAMAGE_EFFECT:
            continue
        if row.get('isPreview'):
            continue
        if (row.get('effectId') != FINAL_DAMAGE_EFFECT or not _ungated(row)
                or _mask_letters(row) not in CASTER_STATE_MASKS or row.get('triggers') != 'I'
                or row.get('delay') or row.get('random') or row.get('duration') != 1):
            raise SystemExit('touch spell %s, attached to state %s, lends its bearer something '
                             'no rule reads yet' % (child.get('id'), state))
        buffs['final'] = buffs.get('final', 0) + int(row.get('value') or 0)
    if buffs and not any(row.get('effectId') == REMOVES_SPELL_EFFECTS and row.get('value') == child.get('id')
                         and row.get('triggers') == 'Eo%d' % state for row in child_level['effects']):
        raise SystemExit('touch spell %s keeps what it lends once state %s is left' % (child.get('id'), state))
    return buffs


def state_buffs(raw_spells, spells, spell_levels, barred=frozenset()):
    """{state: {stat: value}} the tracked states of a class lend its caster the turn a cast puts them on."""
    tracked = tracked_caster_states(raw_spells, spell_levels, barred)
    out = {}
    for rank in itertools.chain.from_iterable(_ranks_of(raw_spells, spell_levels)):
        for effect_id, state, row in _caster_state_rows(rank.get('effects')):
            child = spells.get(str(row.get('diceNum')))
            if (effect_id != STATE_ON or state not in tracked or child is None
                    or not _plain_state_row(effect_id, state, row)):
                continue
            found = state_buff(state, child, child_rank(child, int(row.get('diceSide') or 0), spell_levels))
            if out.setdefault(state, found) != found:
                raise SystemExit('caster state %s lends one thing or another' % state)
    return {state: found for state, found in sorted(out.items()) if found}


def build_state_buffs(breeds, spells, spell_levels, barred=frozenset()):
    """{class: state_buffs} for the classes with one."""
    out = {}
    for bid, app_name in CLASS_ID_TO_NAME.items():
        raw_spells = [spells[str(sid)] for sid in (breeds.get(str(bid)) or {}).get('breedSpellsId') or []
                      if str(sid) in spells]
        found = state_buffs(raw_spells, spells, spell_levels, barred)
        if found:
            out[app_name] = found
    return out


# "x#1% damage sustained" on the fighters the row targets
DAMAGE_TAKEN_EFFECT = 1163
# Removes the effects of a spell, the spell id in value
REMOVES_SPELL_EFFECTS = 406
# Direct damage, and damage from an enemy of the bearer
DIRECT_DAMAGE_TRIGGERS = frozenset(('D', 'DBE'))
# Rows casting the spell in diceNum at the rank in diceSide
CASTS_A_SPELL = frozenset((792, 1160, 2960))


def _ungated(effect):
    """True for a target mask of plain letters, no state, life or id test."""
    tokens = [token for token in str(effect.get('targetMask') or '').split(',') if token]
    return bool(tokens) and all(len(token) == 1 and token.isalpha() for token in tokens)


def _on_direct_damage(triggers):
    codes = {code for code in str(triggers or '').split('|') if code}
    return bool(codes) and codes <= DIRECT_DAMAGE_TRIGGERS


def _damage_taken_on_enemy(effect):
    """A row multiplying what any enemy it lands on takes, the tooltip's own copy left out."""
    return (effect.get('effectId') == DAMAGE_TAKEN_EFFECT and not effect.get('isPreview')
            and _ungated(effect) and 'A' in _mask_letters(effect)
            and _on_direct_damage(effect.get('triggers'))
            and not effect.get('delay') and not effect.get('random')
            and bool(effect.get('duration')))


def raises_damage_taken(effect):
    """A row raising what any enemy it lands on takes from the caster's hits."""
    return _damage_taken_on_enemy(effect) and int(effect.get('diceNum') or 0) > 100


def _lands_a_hit_now(effect):
    return ((effect.get('effectId') in DAMAGE_EFFECTS
             or effect.get('effectId') == BEST_ELEMENT_EFFECT)
            and effect.get('triggers') == 'I' and not effect.get('delay')
            and bool(effect.get('diceNum') or effect.get('diceSide')))


def damage_taken_at(effects, spell_id):
    """(percent, ends on the next hit) one effect list puts on an enemy, or None."""
    effects = effects or []
    if (any(_damage_taken_on_enemy(effect) and not raises_damage_taken(effect)
            for effect in effects) and any(_lands_a_hit_now(effect) for effect in effects)):
        raise SystemExit('touch spell %s lowers the damage taken of an enemy it hits' % spell_id)
    rows = [effect for effect in effects if raises_damage_taken(effect)]
    if not rows:
        return None
    if len(rows) > 1:
        raise SystemExit('touch spell %s puts %d damage taken rows on one enemy'
                         % (spell_id, len(rows)))
    if any(_lands_a_hit_now(effect) for effect in effects[effects.index(rows[0]) + 1:]):
        raise SystemExit('touch spell %s raises the damage taken before its own hit' % spell_id)
    ends = any(effect.get('effectId') == REMOVES_SPELL_EFFECTS
               and effect.get('value') == spell_id
               and _on_direct_damage(effect.get('triggers'))
               for effect in effects)
    return int(rows[0].get('diceNum') or 0), ends


def _check_cast_spells(rank, spell_id, spells, spell_levels, seen=frozenset()):
    """Stop if a spell the rank casts puts a damage taken on an enemy, which no rule reads."""
    for key in ('effects', 'criticalEffect'):
        for effect in rank.get(key) or []:
            child = (spells or {}).get(str(effect.get('diceNum')))
            cast = (effect.get('diceNum'), effect.get('diceSide'))
            if effect.get('effectId') not in CASTS_A_SPELL or child is None or cast in seen:
                continue
            child_level = child_rank(child, int(effect.get('diceSide') or 0), spell_levels)
            if any(raises_damage_taken(row) for row_key in ('effects', 'criticalEffect')
                   for row in child_level.get(row_key) or []):
                raise SystemExit('touch spell %s casts %s, whose damage taken on an enemy '
                                 'has no rule yet' % (spell_id, child.get('id')))
            _check_cast_spells(child_level, spell_id, spells, spell_levels, seen | {cast})


def damage_taken_entry(spell, spell_levels, spells=None, bombs=None, text=None):
    """What a cast multiplies one enemy's damage taken by, per rank, or None."""
    levels_req, casting = [], []
    percents, criticals, stacks, ends, placed = [], [], [], [], []
    for lid in spell.get('spellLevels') or []:
        rank = spell_levels.get(str(lid))
        if not rank:
            continue
        levels_req.append(max(1, int(rank.get('minPlayerLevel') or 1)))
        casting.append({key: int(rank.get(field) or 0)
                        for key, field in CASTING_FIELDS.items()})
        _check_cast_spells(rank, spell.get('id'), spells, spell_levels)
        carriers = [(spell.get('id'), rank, None)]
        for effect in rank.get('effects') or []:
            child = placed_child(effect, spells, bombs)
            if child is None:
                continue
            when = ('state' if STATE_IN_TARGET_MASK.findall(str(effect.get('targetMask') or ''))
                    else PLACED_BY_EFFECT[effect.get('effectId')][1])
            carriers.append((child[0], child_rank(spells[str(child[0])], child[1], spell_levels),
                             when))
        found = None
        for carrier_id, carrier_rank, when in carriers:
            normal = damage_taken_at(carrier_rank.get('effects'), carrier_id)
            critical = (damage_taken_at(carrier_rank.get('criticalEffect'), carrier_id)
                        if carrier_rank.get('criticalHitProbability') else normal)
            if normal is None and critical is None:
                continue
            if found is not None:
                raise SystemExit('touch spell %s puts damage taken rows from two spells'
                                 % spell.get('id'))
            if normal is None or critical is None or critical[1] != normal[1]:
                raise SystemExit('touch spell %s puts damage taken on one kind of hit only, '
                                 'or one that ends otherwise on a critical hit' % carrier_id)
            cap = int(carrier_rank.get('maxStack') or 0)
            found = (normal[0], critical[0], cap if cap > 0 else None, normal[1], when)
        percents.append(found[0] if found else 0)
        criticals.append(found[1] if found else 0)
        stacks.append(found[2] if found else None)
        ends.append(found[3] if found else False)
        placed.append(found[4] if found else None)
    if not any(percents):
        return None
    entry = {
        'spell_id': spell['id'],
        'name': spell.get('nameId') or '',
        'levels': levels_req,
        'casting': {key: [level[key] for level in casting] for key in CASTING_FIELDS
                    if any(level[key] for level in casting)} or None,
        'percent': percents,
    }
    if criticals != percents:
        entry['percent_critical'] = criticals
    entry['stacks'] = stacks
    if any(ends):
        entry['ends_on_hit'] = ends
    if any(placed):
        entry['placed'] = placed
    if text:
        entry['text'] = dict(text)
    return entry


def build_damage_taken(breeds, spells, spell_levels, bombs=None, text=None, by_class=None,
                       barred=frozenset()):
    """{class: [damage_taken_entry]} over each class's spell book."""
    out = {}
    for bid, app_name in CLASS_ID_TO_NAME.items():
        seen = set()
        for sid in (breeds.get(str(bid)) or {}).get('breedSpellsId') or []:
            spell = spells.get(str(sid))
            if not spell or sid in seen:
                continue
            seen.add(sid)
            entry = damage_taken_entry(spell, spell_levels, spells, bombs, text)
            if entry:
                out.setdefault(app_name, []).append(entry)
        hitting = [spells[str(s['id'])] for s in (by_class or {}).get(app_name) or []]
        lone = [entry for entry in out.get(app_name) or []
                if entry['spell_id'] not in {raw.get('id') for raw in hitting}]
        if by_class is not None and lone:
            add_caster_states(lone, [spells[str(entry['spell_id'])] for entry in lone], spells,
                              spell_levels, hitting, barred)
    return out


def _spells_putting_on(assumed, ranks_of):
    """{assumed state: id of the one class spell that puts it on for good}, ranks_of being {spell id: its ranks}."""
    out = {}
    for state in sorted(assumed):
        found = [sid for sid, ranks in ranks_of.items() if state in _states_worn_for_good(ranks)]
        if len(found) != 1:
            raise SystemExit('touch state %s is put on for good by spells %s; that shape has no '
                             'rule yet' % (state, found))
        out[state] = found[0]
    return out


def _levels_out_of(state, spell, spell_levels):
    """The levels table, the spell's ranks without the rows that need their caster in the state."""
    out = dict(spell_levels)
    for lid in spell.get('spellLevels') or []:
        level = spell_levels.get(str(lid))
        if level:
            out[str(lid)] = dict(level, **{
                key: [row for row in level.get(key) or [] if state not in _caster_states(row)]
                for key in ('effects', 'criticalEffect')})
    return out


def _rows_of_assumed_states(decoded, put_on_by, decode_without, known_from):
    """{state: {'spell_id': the spell putting it on, 'rows': indexes of the rows that read otherwise out of it, 'from_level': the level that spell is known from}}."""
    def lines(entry):
        entry = entry or {}
        plain = entry.get('non_crit_ranges') or []
        return list(zip(entry.get('elements') or [], plain, entry.get('crit_ranges') or plain))

    out = {}
    for state, spell_id in sorted(put_on_by.items()):
        without = lines(decode_without(state))
        rows = [index for index, line in enumerate(lines(decoded)) if line not in without]
        if rows:
            elements = decoded['elements']
            if decoded['levels_req'][0] < known_from[spell_id] and (
                    rows != list(range(len(elements)))[-len(rows):]
                    or not all(str(elements[row]).startswith('buff_') for row in rows)):
                raise SystemExit('touch spell %s is known before %s and hits otherwise under it, which no rule '
                                 'reads yet' % (decoded['id'], spell_id))
            out[int(state)] = {'spell_id': spell_id, 'rows': rows, 'from_level': known_from[spell_id]}
    return out


def assumed_state_boosts(breeds, spells, spell_levels):
    """{spell id: {'levels_req', 'lends': {stat: [per rank]}}} what a spell putting on an assumed state lends its caster for as long as the state."""
    out = {}
    for bid in CLASS_ID_TO_NAME:
        ranks_of = {sid: _levels_of(spells[str(sid)], spell_levels)
                    for sid in (breeds.get(str(bid)) or {}).get('breedSpellsId') or [] if str(sid) in spells}
        assumed = _assumed_states([level for ranks in ranks_of.values() for level in ranks])
        for state, spell_id in _spells_putting_on(assumed, ranks_of).items():
            lends = {}
            for index, rank in enumerate(ranks_of[spell_id]):
                lasts = {row['duration'] for row in rank['effects']
                         if row['effectId'] == STATE_ON and str(row.get('value')) == state}
                for row in rank['effects']:
                    if (row['effectId'] in BUFF_EFFECTS and row['duration'] in lasts and _ungated(row)
                            and str(row.get('targetMask')) == 'C' and row.get('triggers') == 'I'):
                        stat = BUFF_EFFECTS[row['effectId']].split('_', 1)[1]
                        lends.setdefault(stat, [0] * len(ranks_of[spell_id]))[index] += row['diceNum']
            if lends:
                out[spell_id] = {'levels_req': [rank['minPlayerLevel'] for rank in ranks_of[spell_id]],
                                 'lends': lends}
    return out


def _levels_of(spell, spell_levels):
    return [spell_levels[str(level_id)] for level_id in spell.get('spellLevels') or []
            if str(level_id) in spell_levels]


def weapon_boost_ids(spells, spell_levels):
    """The common spells that do nothing but raise the caster's weapon damage."""
    return sorted(spell['id'] for spell in spells.values()
                  if spell.get('typeId') == COMMON_SPELL_TYPE and _levels_of(spell, spell_levels)
                  and all(level.get('effects') and all(
                      row['effectId'] == WEAPON_DAMAGE_EFFECT and _mask_letters(row) == {'C'}
                      for row in level['effects'] + (level.get('criticalEffect') or []))
                      for level in _levels_of(spell, spell_levels)))


def weapon_boosts(spells, spell_levels):
    """One shared entry per spell of weapon_boost_ids: its percent, turns, cost and cooldown per rank."""
    out = []
    for spell_id in weapon_boost_ids(spells, spell_levels):
        spell = spells[str(spell_id)]
        levels = _levels_of(spell, spell_levels)
        if any(len(level[key]) != 1 for level in levels for key in ('effects', 'criticalEffect')):
            raise SystemExit('touch spell %s has a rank without its one weapon damage row' % spell_id)
        normal, critical = ([level[key][0] for level in levels] for key in ('effects', 'criticalEffect'))
        casting = {key: [level.get(field) or 0 for level in levels] for key, field in CASTING_FIELDS.items()}
        out.append({'name': spell['nameId'], 'id': spell_id,
                    'levels_req': [level['minPlayerLevel'] for level in levels],
                    'elements': [WEAPON_DAMAGE_BUFF],
                    'non_crit_ranges': [[str(row['diceNum']) for row in normal]],
                    'crit_ranges': [[str(row['diceNum']) for row in critical]],
                    'casting': {key: values for key, values in casting.items() if any(values)},
                    'weapon_boost': {'type': None, 'turns': [row['duration'] for row in normal]}})
    return out


def taught_spell_ids(items, spell_levels):
    """Ids of the spells an item teaches."""
    return {level['spellId'] for item in items.values() for row in item.get('possibleEffects') or []
            if row and row.get('effectId') == TEACHES_A_SPELL_EFFECT
            for level in [spell_levels.get(str(row.get('value')))] if level}


def common_spell_ids(spells, spell_levels, items):
    """The common spells an item teaches, without the weapon boosts."""
    taught = taught_spell_ids(items, spell_levels)
    return sorted({spell['id'] for spell in spells.values()
                   if spell.get('typeId') == COMMON_SPELL_TYPE and spell['id'] in taught}
                  - set(weapon_boost_ids(spells, spell_levels)))


def common_spells(spells, spell_levels, items):
    """One shared entry per common spell with a row the site reads."""
    decoded = [decode_spell(spells[str(spell_id)], spell_levels, spells, {}, frozenset())
               for spell_id in common_spell_ids(spells, spell_levels, items)]
    return [entry for entry in decoded if entry]


def build(breeds, spells, spell_levels, bombs=None, barred=frozenset()):
    by_class = {}
    for bid, app_name in CLASS_ID_TO_NAME.items():
        breed = breeds.get(str(bid))
        if breed is None:
            continue
        spell_ids = breed.get('breedSpellsId') or []
        damage_spells, decoded_from = [], []
        seen = set()
        ranks_of = {sid: [spell_levels[str(lid)]
                          for lid in (spells.get(str(sid)) or {}).get('spellLevels') or []
                          if str(lid) in spell_levels] for sid in spell_ids}
        assumed = _assumed_states([level for ranks in ranks_of.values() for level in ranks])
        put_on_by = _spells_putting_on(assumed, ranks_of)
        for sid in spell_ids:
            spell = spells.get(str(sid))
            if not spell or sid in seen:
                continue
            seen.add(sid)
            decoded = decode_spell(spell, spell_levels, spells, bombs, assumed)
            if decoded and any(str(token).startswith('buff_')
                               for token in decoded.get('elements') or []):
                _screen_kept_buff(spell)
            if decoded:
                relied_on = _rows_of_assumed_states(
                    decoded, put_on_by, lambda state, spell=spell: decode_spell(
                        spell, _levels_out_of(state, spell, spell_levels), spells, bombs,
                        assumed - {state}),
                    {known: ranks[0].get('minPlayerLevel') or 1 for known, ranks in ranks_of.items() if ranks})
                if relied_on:
                    decoded['assumed_states'] = relied_on
                damage_spells.append(decoded)
                decoded_from.append(spell)
        add_caster_states(damage_spells, decoded_from, spells, spell_levels, barred=barred)
        by_class[app_name] = damage_spells
    return by_class


def build_spell_names(by_class, spells_by_lang):
    """{fr_name: {lang: localized name}} for every damage spell."""
    out = {}
    for spells in by_class.values():
        for s in spells:
            sid = str(s['id'])
            fr = s['name']
            names = {}
            for lang in LANGS:
                rec = (spells_by_lang.get(lang) or {}).get(sid)
                names[lang] = (rec or {}).get('nameId') or fr
            out[fr] = names
    return out


def render_damage_taken(taken_by_class):
    lines = ["TOUCH_DAMAGE_TAKEN = {"]
    for cls, entries in sorted((taken_by_class or {}).items()):
        lines.append("    %s: [" % json.dumps(cls))
        for entry in sorted(entries, key=lambda e: (e['name'], e['spell_id'])):
            text = pprint.pformat(entry, width=88, sort_dicts=False)
            lines.append(textwrap.indent(text, " " * 8) + ",")
        lines.append("    ],")
    lines.append("}")
    return lines


def build_ap_back(game_version, data_url, fetched, bombs, by_class, taken_by_class=None):
    """touch_spell_rows.ap_back on the tables already fetched and the ones it needs beside them."""
    try:
        from . import touch_spell_rows
    except ImportError:
        import touch_spell_rows
    tables = {(table, lang): fetched.get((table, lang)) or fetch_table(data_url, table, lang)
              for table, lang in touch_spell_rows.TABLES}
    return touch_spell_rows.ap_back(game_version, tables, bombs, by_class, taken_by_class)


def render_ap_back(tables):
    try:
        from .generate_damage_spells import render_ap_back as render
    except ImportError:
        from generate_damage_spells import render_ap_back as render
    lines = []
    for name, by_class in zip(('TOUCH_AP_BACK', 'TOUCH_AP_BACK_NOT_COUNTED', 'TOUCH_AP_BACK_STATES_UNSURE'),
                              tables):
        lines += [""] + render(name, by_class)
    return lines


def emit_module(by_class, spell_names, path, taken_by_class=None, ap_back=({}, {}, {}), barred=frozenset(),
                lent=None, worn=None):
    lines = [
        "# AUTO-GENERATED by itemscraper/get_spells_touch.py -- do not edit by hand.",
        "# Dofus Touch damage spells per class, decoded from the Touch spell data.",
        "from .dofus_constants import Spell, Effects, EARTH, FIRE, WATER, AIR, NEUTRAL",
        "",
        "TOUCH_DAMAGE_SPELLS = {",
    ]
    for cls, spells in sorted(by_class.items()):
        lines.append("    %s: [" % json.dumps(cls))
        for s in sorted(spells, key=lambda sp: (sp['name'], sp['id'])):
            elems = ", ".join(element_const(e) for e in s['elements'])
            lines.append("        Spell(%s, %s, Effects(" % (
                json.dumps(s['name'], ensure_ascii=False), s['levels_req']))
            lines.append("            %s," % json.dumps(s['non_crit_ranges']))
            lines.append("            %s," % (None if s['crit_ranges'] is None
                                                else json.dumps(s['crit_ranges'])))
            lines.append("            [%s]," % elems)
            if any(s.get('steals') or ()):
                lines.append("            steals=%r," % (s['steals'],))
            heals = [str(token).startswith(HEAL_TOKEN % '') for token in s['elements']]
            if any(heals):
                lines.append("            heals=%r," % (heals,))
            tail = []
            if s.get('aggregates'):
                tail.append("aggregates=%r" % (s['aggregates'],))
            if s.get('stacks'):
                tail.append("stacks=%d" % s['stacks'])
            if s.get('casting'):
                tail.append("casting=%s" % json.dumps(s['casting'], sort_keys=True))
            # Links to chardata/spell_reference/touch.json
            if s.get('id') is not None:
                tail.append("spell_id=%d" % s['id'])
            # repr, not json: json would turn the int row index into "0"
            if s.get('conditional'):
                tail.append("conditional=%r"
                            % (dict(sorted(s['conditional'].items())),))
            if s.get('delayed'):
                tail.append("delayed=%r" % (dict(sorted(s['delayed'].items())),))
            if s.get('delayed_crit') is not None:
                tail.append("delayed_crit=%r"
                            % (dict(sorted(s['delayed_crit'].items())),))
            if s.get('waiting_buffs'):
                tail.append("waiting_buffs=%r" % (dict(sorted(s['waiting_buffs'].items())),))
            if s.get('stacks_on_recast'):
                tail.append("stacks_on_recast=True")
            if s.get('late_once'):
                tail.append("late_once=True")
            if s.get('caster_states'):
                tail.append("caster_states=%s" % json.dumps(s['caster_states'], sort_keys=True))
            if s.get('assumed_states'):
                tail.append("assumed_states=%r" % (s['assumed_states'],))
            if s.get('weapon_boost'):
                tail.append("weapon_boost=%r" % (s['weapon_boost'],))
            lines.append("        )%s)," % (", " + ", ".join(tail) if tail else ""))
        lines.append("    ],")
    if 'default' not in by_class:
        lines.append("    'default': [],")
    lines.append("}")
    lines.append("")
    lines.extend(render_damage_taken(taken_by_class))
    lines.extend(render_ap_back(ap_back))
    lines += ["", "TOUCH_STATES_WITHOUT_WEAPON = %r" % (tuple(sorted(barred)),)]
    lines += ["", "TOUCH_STATE_BUFFS = " + pprint.pformat(lent or {}, width=88)]
    lines += ["", "TOUCH_ASSUMED_STATE_BOOSTS = " + pprint.pformat(worn or {}, width=88)]
    lines.append("")
    lines.append("TOUCH_SPELL_NAMES = " + json.dumps(spell_names, ensure_ascii=False, indent=1, sort_keys=True))
    Path(path).write_text("\n".join(lines) + "\n", encoding='utf-8')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--module-out', default=None,
                   help='Where the module is written (default: the module of the channel)')
    p.add_argument('--skip-images', action='store_true', help='Skip the spell-icon download')
    touch_channels.add_channel_argument(p)
    args = p.parse_args(argv)
    key = touch_channels.game_version(args.channel)
    module_out = args.module_out or str(MODULE_DIR / ('dofus_constants_%s_spells.py' % key))

    data_url, assets_url = resolve_config(args.channel)
    print(f"Dofus Touch data proxy ({args.channel}): {data_url}")
    breeds = fetch_table(data_url, 'Breeds')
    spell_levels = fetch_table(data_url, 'SpellLevels')
    spells_by_lang = {lang: fetch_table(data_url, 'Spells', lang) for lang in LANGS}
    spells = spells_by_lang['fr']
    bombs = fetch_table(data_url, BOMB_TABLE)
    states = fetch_table(data_url, 'SpellStates')
    barred = states_without_weapon(states)
    taken_text = {lang: (fetch_table(data_url, 'Effects', lang).get(str(DAMAGE_TAKEN_EFFECT))
                         or {}).get('descriptionId') for lang in LANGS}
    print(f"  Breeds={len(breeds)} Spells={len(spells)} SpellLevels={len(spell_levels)} "
          f"{BOMB_TABLE}={len(bombs)}")

    by_class = build(breeds, spells, spell_levels, bombs, barred)
    taken_by_class = build_damage_taken(
        breeds, spells, spell_levels, bombs,
        {lang: text for lang, text in taken_text.items() if text}, by_class, barred)
    items = fetch_table(data_url, 'Items')
    shared = {'default': weapon_boosts(spells, spell_levels) + common_spells(spells, spell_levels, items)}
    spell_names = build_spell_names({**by_class, **shared}, spells_by_lang)
    fetched = {('Breeds', 'fr'): breeds, ('SpellLevels', 'fr'): spell_levels,
               ('SpellStates', 'fr'): states}
    fetched.update((('Spells', lang), table) for lang, table in spells_by_lang.items())
    ap_back = build_ap_back(key, data_url, fetched, bombs, by_class, taken_by_class)
    emit_module({**by_class, **shared}, spell_names, module_out, taken_by_class, ap_back, barred,
                build_state_buffs(breeds, spells, spell_levels, barred),
                assumed_state_boosts(breeds, spells, spell_levels))

    total = sum(len(v) for v in by_class.values())
    print(f"Wrote {total} damage spells across {len(by_class)} classes to {module_out}")
    print("  damage taken: " + ", ".join(
        "%s %s" % (cls, entry['name']) for cls, entries in sorted(taken_by_class.items())
        for entry in entries))
    print("  AP given back: " + ", ".join(
        "%s %s" % (cls, entry['name']) for cls, table in sorted(ap_back[0].items())
        for entry in table['spells']))
    empty = [c for c, v in by_class.items() if not v]
    if empty:
        print("  classes with no damage spells: " + ", ".join(empty))

    if not args.skip_images:
        by_class_spells = {**class_spells(breeds, spells),
                           'default': [spells[str(spell_id)] for spell_id in
                                       weapon_boost_ids(spells, spell_levels)
                                       + common_spell_ids(spells, spell_levels, items)]}
        skip, dest_dir = (), SPELLS_STATIC
        if args.channel != touch_channels.DEFAULT_CHANNEL:
            reference = fetch_table(resolve_config()[0], 'Spells')
            skip = unchanged_spell_names(by_class_spells, spells, reference, SPELLS_STATIC)
            dest_dir = SPELLS_ROOT / touch_channels.static_subdir(args.channel)
            print(f"  {len(skip)} spell icons identical to login and on disk there, not fetched")
        download_spell_images(by_class_spells, spells, assets_url, dest_dir, skip)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
