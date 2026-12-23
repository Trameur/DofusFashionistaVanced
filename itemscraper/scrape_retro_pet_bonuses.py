#!/usr/bin/env python
# coding=utf-8

"""Build retro_pet_bonuses.json, the bonus each Retro pet reaches once fed.

With --from-client the caps are the field "ef" of the items lang. A pet the lang
does not settle keeps what the file holds. On 1.50.2 those are Snow Bow Meow,
which has no cap there: its 40 Prospecting comes from the fan site scrape of
June 2026; and Solar Bear, two items of one name with two caps, left empty.

Without it, dofux.org's food block per pet, then Solomonk; French names map to
English through the ankama id in the retro_raw lang files.
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata

import requests

CURRENT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIRECTORY)
for _path in (PROJECT_ROOT, CURRENT_DIRECTORY):
    if _path not in sys.path:
        sys.path.append(_path)
from store_item_obtainment import get_items_db_path  # noqa: E402
import retro_release  # noqa: E402

DOFUX_URL = 'https://www.dofux.org/item-familier.dx'
RAW_DIR = os.path.join(CURRENT_DIRECTORY, 'retro_raw')
OUT_PATH = os.path.join(CURRENT_DIRECTORY, 'retro_pet_bonuses.json')

ELEMENTS = {'feu': 'Fire', 'terre': 'Earth', 'air': 'Air', 'eau': 'Water', 'neutre': 'Neutral'}
# French "en <word>" food stat -> internal stat name.
FOOD_STATS = {
    'force': 'Strength', 'intelligence': 'Intelligence', 'chance': 'Chance',
    'agilite': 'Agility', 'vitalite': 'Vitality', 'sagesse': 'Wisdom',
    'prospection': 'Prospecting', 'initiative': 'Initiative', 'soins': 'Heals',
    'dommages': 'Damage', 'pods': 'Pods', 'pod': 'Pods', 'renvoi': 'Reflects',
    'renvois': 'Reflects',
}

# Manual bonuses (keyed by English items_retro.db name) that win over the
# scrape; dofux omits a "Nourriture" block for some quest-reward pets.
OVERRIDES = {
    'Nomoon': [['Prospecting', 80]],
    'Bworky': [['Pods', 1000]],
    'Peki': [['Vitality', 400]],
    'Armoured Dragoone': [['Wisdom', 50]],
    'Black Dragoone': [['Wisdom', 50]],
    'Golden Dragoone': [['Wisdom', 50]],
    'Pink Dragoone': [['Wisdom', 50]],
    'Red Dragoone': [['Wisdom', 50]],
}

PET_TYPE = 18
# The characteristics the items lang gives the best value of, by its own code
CLIENT_STATS = {
    'c10': 'Strength', 'c11': 'Vitality', 'c12': 'Wisdom', 'c13': 'Chance', 'c14': 'Agility', 'c15': 'Intelligence',
    'c17': 'Power', 'c80': 'Damage', 'c44': 'Initiative', 'c48': 'Prospecting', 'c49': 'Heals', 'c50': 'Reflects',
    'c96': 'Pods', 'c33': '% Earth Resist', 'c34': '% Fire Resist', 'c35': '% Water Resist', 'c36': '% Air Resist',
    'c37': '% Neutral Resist',
}

_FOOD_RE = re.compile(
    r'(\d+)\s*[àa]\s*(\d+)\s*(?:en|[àa]\s+la)\s+([A-Za-zàâçéèêëîïôûùü]+)', re.I)
_PCTDMG_RE = re.compile(r'(\d+)\s*[àa]\s*(\d+)\s*%\s*de\s+dommages', re.I)
_RES_RE = re.compile(
    r'(\d+)\s*[àa]\s*(\d+)\s*%\s*de\s+r[ée]sistance[^.(]*?(feu|terre|air|eau|neutre)', re.I)
_NAME_RE = re.compile(r'<center>\s*<B>([^<]+)</B>')


def _norm(text):
    folded = ''.join(c for c in unicodedata.normalize('NFKD', text or '')
                     if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9]+', ' ', folded).strip()


def _strip_tags(html):
    return re.sub(r'<[^>]+>', ' ', html)


def _parse_dofux(html):
    """{normalized FR pet name: [[stat, max], ...]} from the dofux familier page."""
    pets = {}
    names = list(_NAME_RE.finditer(html))
    for index, match in enumerate(names):
        fr_name = match.group(1).strip()
        end = names[index + 1].start() if index + 1 < len(names) else match.end() + 2500
        block = html[match.end():end]
        if 'Nourriture' not in block:
            continue
        segment = _strip_tags(block.split('Nourriture', 1)[1].split('Le maximum')[0])

        bonuses = []
        seen = set()

        def add(stat, value):
            key = (stat, value)
            if stat and key not in seen:
                seen.add(key)
                bonuses.append([stat, value])

        for _lo, hi, word in _FOOD_RE.findall(segment):
            add(FOOD_STATS.get(_norm(word)), int(hi))
        for _lo, hi in _PCTDMG_RE.findall(segment):
            add('% Weapon Damage', int(hi))
        for _lo, hi, element in _RES_RE.findall(segment):
            add('%% %s Resist' % ELEMENTS[element.lower()], int(hi))

        if bonuses:
            pets[_norm(fr_name)] = bonuses
    return pets


_SOLOMONK_LIST = 'https://solomonk.fr/fr/equipements/18/familier'
_SOLOMONK_AJAX = 'https://solomonk.fr/ajax/select_stuff.php'
_CARD_RE = re.compile(
    r'card-solo-item-title"><a href="https://solomonk\.fr/fr/equipement/(\d+)/')
_EFFECT_LINE_RE = re.compile(r'<span class="font-weight-bold">([^<]+)</span>')


def _parse_effect_lines(lines):
    bonuses = []
    seen = set()

    def add(stat, value):
        key = (stat, value)
        if stat and key not in seen:
            seen.add(key)
            bonuses.append([stat, value])

    for line in lines:
        for _lo, hi, word in _FOOD_RE.findall(line):
            add(FOOD_STATS.get(_norm(word)), int(hi))
        for _lo, hi in _PCTDMG_RE.findall(line):
            add('% Weapon Damage', int(hi))
        for _lo, hi, element in _RES_RE.findall(line):
            add('%% %s Resist' % ELEMENTS[element.lower()], int(hi))
    return bonuses


def _fetch_solomonk_pets():
    session = requests.Session()
    session.headers['User-Agent'] = 'Mozilla/5.0'
    session.get(_SOLOMONK_LIST, timeout=60)
    pets = {}
    offset = 0
    empty_streak = 0
    for _ in range(80):
        response = session.get(_SOLOMONK_AJAX, timeout=60, params={
            'lang': 'fr', 'Q': 10, 'O': offset, 'T': '18',
        }, headers={'Referer': _SOLOMONK_LIST,
                    'X-Requested-With': 'XMLHttpRequest'})
        try:
            html = response.json().get('html') or ''
        except ValueError:
            html = ''
        cards = list(_CARD_RE.finditer(html))
        if not cards:
            empty_streak += 1
            if empty_streak > 2:
                break
            import time
            time.sleep(2.0)
            continue
        empty_streak = 0
        for index, match in enumerate(cards):
            end = cards[index + 1].start() if index + 1 < len(cards) else len(html)
            lines = _EFFECT_LINE_RE.findall(html[match.end():end])
            bonuses = _parse_effect_lines(lines)
            if bonuses:
                pets[int(match.group(1))] = bonuses
        offset += 10
        import time
        time.sleep(0.4)
    return pets


def release_paths(release=retro_release.MAIN):
    """(raw folder, output file) of a release; the beta writes into its work folder."""
    if retro_release.is_beta(release):
        return (str(retro_release.raw_dir(release)),
                str(retro_release.work_dir(release) / os.path.basename(OUT_PATH)))
    return RAW_DIR, OUT_PATH


def release_db_path(release=retro_release.MAIN):
    """The items database of a release, main's while the beta has none registered."""
    try:
        return get_items_db_path(retro_release.version_key(release))
    except KeyError:
        retro_release.notice('pet bonuses: no %s database yet, the feedable pets come from main'
                             % retro_release.version_key(release))
        return get_items_db_path('retro')


def _lang_names(lang, raw_dir=RAW_DIR):
    with open(os.path.join(raw_dir, 'items_%s.json' % lang), encoding='utf-8') as in_file:
        return (json.load(in_file).get('I') or {}).get('u') or {}


def _db_feedable_en_names(db_path=None):
    """EN names of pets with no characteristic stats (so candidates for variants)."""
    conn = sqlite3.connect(db_path or get_items_db_path('retro'))
    cursor = conn.cursor()
    pet_type = cursor.execute("SELECT id FROM item_types WHERE name = 'Pet'").fetchone()[0]
    rows = cursor.execute(
        """SELECT name FROM items i WHERE type = ? AND id < 10000000 AND NOT EXISTS
               (SELECT 1 FROM stats_of_item s WHERE s.item = i.id)""", (pet_type,)).fetchall()
    conn.close()
    return sorted(name for (name,) in rows)


def client_bonuses(items, en_by_id, feedable, current):
    """(bonuses of each feedable pet from the items lang, names kept as the current file has them).

    A pet that had none goes to the end: the variants are numbered in the order of the file, and builds keep the number.
    """
    found = {}
    for key, item in items.items():
        name = en_by_id.get(int(key))
        if isinstance(item, dict) and item.get('t') == PET_TYPE and name in feedable:
            found.setdefault(name, []).append({CLIENT_STATS[code]: cap for code, cap in (item.get('ef') or {}).items()})
    result, kept, new = {}, [], {}
    for name in list(current) + sorted(set(feedable) - set(current)):
        caps = found.get(name) or [{}]
        written = current.get(name, [])
        if not caps[0] or any(other != caps[0] for other in caps):
            result[name] = written
            if written or any(caps):
                kept.append(name)
        elif written:
            stats = [stat for stat, _cap in written if stat in caps[0]]
            result[name] = [[stat, caps[0][stat]] for stat in stats + [stat for stat in caps[0] if stat not in stats]]
        else:
            new[name] = [[stat, cap] for stat, cap in caps[0].items()]
    return {**result, **new}, kept


def write_client_bonuses(raw_dir, out_path, db_path):
    en_by_id = {int(key): item.get('n') for key, item in _lang_names('en', raw_dir).items() if isinstance(item, dict)}
    current = {}
    if os.path.exists(out_path):
        with open(out_path, encoding='utf-8') as existing_file:
            current = json.load(existing_file)
    result, kept = client_bonuses(_lang_names('fr', raw_dir), en_by_id, _db_feedable_en_names(db_path), current)
    for name in result:
        if result[name] != current.get(name):
            print('  %s: %s -> %s' % (name, current.get(name), result[name]))
    with open(out_path, 'w', encoding='utf-8') as out_file:
        json.dump(result, out_file, ensure_ascii=False, indent=2)
    print('Wrote %s from the items lang: %d pets, %d with bonuses; the lang does not settle %s, kept as they were.'
          % (out_path, len(result), sum(1 for caps in result.values() if caps), kept))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-shrink', action='store_true',
                        help='write even when pets the file had lost their bonuses')
    parser.add_argument('--from-client', action='store_true',
                        help='read the caps in the items lang of the client, nothing asked from dofux or Solomonk')
    retro_release.add_release_argument(parser)
    args = parser.parse_args(argv)
    raw_dir, out_path = release_paths(args.release)
    db_path = release_db_path(args.release) if retro_release.is_beta(args.release) else None
    if args.from_client:
        return write_client_bonuses(raw_dir, out_path, db_path)

    print('Fetching %s ...' % DOFUX_URL)
    html = requests.get(DOFUX_URL, timeout=60, headers={'User-Agent': 'Mozilla/5.0'}).text
    by_fr = _parse_dofux(html)
    print('Parsed bonuses for %d pets from dofux.' % len(by_fr))

    fr_items = _lang_names('fr', raw_dir)
    en_items = _lang_names('en', raw_dir)
    fr_norm_to_id = {_norm(v.get('n')): int(k) for k, v in fr_items.items()
                     if isinstance(v, dict) and v.get('n')}
    en_by_id = {int(k): v.get('n') for k, v in en_items.items() if isinstance(v, dict)}

    # Map scraped FR names -> EN names via ankama id.
    scraped_en = {}
    unmatched = []
    for fr_norm, bonuses in by_fr.items():
        ankama_id = fr_norm_to_id.get(fr_norm)
        en_name = en_by_id.get(ankama_id) if ankama_id is not None else None
        if en_name:
            scraped_en[en_name] = bonuses
        else:
            unmatched.append(fr_norm)

    # Solomonk (live 1.48, id-keyed) overrides dofux.
    print('Fetching the Solomonk pets listing ...')
    solomonk = _fetch_solomonk_pets()
    solomonk_named = 0
    for ankama_id, bonuses in solomonk.items():
        en_name = en_by_id.get(ankama_id)
        if en_name:
            scraped_en[en_name] = bonuses
            solomonk_named += 1
    print('Parsed bonuses for %d pets from Solomonk (%d matched to the db).'
          % (len(solomonk), solomonk_named))

    # Every DB-feedable pet gets a key, so the file is a complete checklist.
    result = {}
    for en_name in _db_feedable_en_names(db_path):
        result[en_name] = scraped_en.get(en_name, [])
    for en_name, bonuses in scraped_en.items():
        result.setdefault(en_name, bonuses)

    # Manual overrides win (and add any pet not otherwise present).
    result.update(OVERRIDES)

    result = dict(sorted(result.items()))

    # A pet whose bonuses go blank loses its variants and renumbers the ones after it, which a saved build keeps: refuse to shrink unless --allow-shrink
    if os.path.exists(out_path):
        with open(out_path, encoding='utf-8') as existing_file:
            existing = json.load(existing_file)
        emptied = sorted(name for name, bonuses in existing.items()
                         if bonuses and not result.get(name))
        if emptied and not args.allow_shrink:
            print('%d pet(s) the file already had lost their bonuses: %s'
                  % (len(emptied), ', '.join(emptied[:15])))
            print('nothing written. Add them to OVERRIDES, or pass '
                  '--allow-shrink if the game really dropped them.')
            return 1

    if retro_release.is_beta(args.release):
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as out_file:
        json.dump(result, out_file, ensure_ascii=False, indent=2)

    filled = sum(1 for v in result.values() if v)
    print('Wrote %s: %d pets (%d with bonuses, %d blank).'
          % (out_path, len(result), filled, len(result) - filled))
    if unmatched:
        print('FR names not matched to an ankama id (%d): %s'
              % (len(unmatched), ', '.join(sorted(unmatched)[:15])))


if __name__ == '__main__':
    raise SystemExit(main())
