# Copyright (C) 2020 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

"""Store the 1.29 monster stats per grade into items_retro.db.

Level, resistances and AP/MP dodges come from Ankama's lang CDN
(retro_raw/monsters_fr.json, category "monsters"), where each grade carries l
plus r = [mp dodge, ap dodge, air, water, fire, earth, neutral]. HP/AP/MP are
mostly server-side in 1.29: the lang carries lp/ap/mp for a small set of
monsters, the rest come from the Solomonk bestiary cards (credited on the About
page), keyed by data-mobid with icon-vita/icon-pa/icon-pm classes. The AJAX
endpoint answers "Restricted access" without a prior visit to the search page
in the same session.

With --from-client nothing is asked from Solomonk: the lang gives every field,
and a monster whose HP it does not carry keeps the rows the database holds.
On 1.50.2 those are 7 monsters (557, 558, 559, 560, 805, 1189 and 2606): their
rows come from Solomonk, last read for the update of 2026-12-15.

Usage (from itemscraper/):
    python store_retro_monster_grades.py [--delay 0.5] [--max-pages N]
"""

import argparse
import http.cookiejar
import json
import os
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.append(CURRENT_DIR)
import retro_release  # noqa: E402
ROOT = os.path.dirname(CURRENT_DIR)
DB_PATH = os.path.join(ROOT, 'fashionistapulp', 'fashionistapulp',
                       'items_retro.db')

BASE = 'https://solomonk.fr'
SEARCH_PAGE = BASE + '/fr/monstres/chercher'
AJAX = BASE + '/ajax/select_monster.php'
BATCH = 10  # the endpoint only honours Q=10
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
COLLAPSE = {
    'CS[bestiaryCollapseSpells]': 'true',
    'CS[bestiaryCollapseSubareas]': 'true',
    'CS[bestiaryCollapseDrops]': 'true',
    'CS[bestiaryCollapseDropsTemporis]': 'true',
}

RANKS_RE = r'((?:\s+data-rank-\d=-?\d+)+)'
LEVEL_RE = re.compile(r'Niv\.<span data-mobid=(\d+)' + RANKS_RE)
CHAR_RE = re.compile(
    r'<li class="icon-entity icon-(vita|pa|pm)" data-mobid=(\d+)' + RANKS_RE)
PCT_RE = re.compile(
    r'<li class="icon-entity icon-(neutral|earth|fire|water|air|pa|pm)">'
    r'<span data-mobid=(\d+)' + RANKS_RE)
RANK_VALUE_RE = re.compile(r'data-rank-(\d)=(-?\d+)')


def parse_ranks(blob):
    return {int(rank): int(value) for rank, value in RANK_VALUE_RE.findall(blob)}


def fetch_page(opener, offset):
    query = urllib.parse.urlencode(
        {'lang': 'fr', 'Q': BATCH, 'O': offset, 'T': 'all', **COLLAPSE})
    req = urllib.request.Request(AJAX + '?' + query, headers={
        'Referer': SEARCH_PAGE, 'X-Requested-With': 'XMLHttpRequest'})
    with opener.open(req, timeout=60) as resp:
        body = resp.read().decode('utf-8', 'replace')
    # The endpoint wraps the cards in {"html": "..."}, with the quotes escaped.
    try:
        body = json.loads(body).get('html', '')
    except ValueError:
        pass
    if 'card-solo-monster-title' not in body:
        return None
    return body


def collect(html, stats):
    for mobid, blob in LEVEL_RE.findall(html):
        stats.setdefault(int(mobid), {})['level'] = parse_ranks(blob)
    for icon, mobid, blob in CHAR_RE.findall(html):
        stats.setdefault(int(mobid), {})[icon] = parse_ranks(blob)
    for icon, mobid, blob in PCT_RE.findall(html):
        stats.setdefault(int(mobid), {})['pct_' + icon] = parse_ranks(blob)


def read_lang_grades(lang_path):
    """{monster id: {grade: fields}} of a monsters lang file, empty when the file is missing."""
    lang_grades = {}
    if not os.path.exists(lang_path):
        print('WARNING: %s missing (run download_retro_langs.py with '
              '--categories monsters); falling back to Solomonk for every '
              'field' % lang_path)
    else:
        with open(lang_path, encoding='utf-8') as fh:
            for mid, entry in json.load(fh)['M'].items():
                if not isinstance(entry, dict):
                    continue
                grades = {}
                # Up to six grades; the monsters carrying a g6 are mostly bosses.
                for gnum in range(1, 7):
                    g = entry.get('g%d' % gnum)
                    if isinstance(g, dict) and 'r' in g and len(g['r']) >= 7:
                        r = g['r']
                        grades[gnum] = {
                            'level': g.get('l'),
                            'mp_dodge': r[0], 'ap_dodge': r[1],
                            'air': r[2], 'water': r[3], 'fire': r[4],
                            'earth': r[5], 'neutral': r[6],
                            # The lang has these for a few monsters only;
                            # None means "ask Solomonk".
                            'lp': g.get('lp'), 'ap': g.get('ap'),
                            'mp': g.get('mp'),
                        }
                if grades:
                    lang_grades[int(mid)] = grades
    return lang_grades


def release_grade_rows(main_rows, lang_grades, known_ids):
    """Main's rows for the monsters a release knows, with the fields its own lang gives put over them."""
    rows, counts = [], {'reused': 0, 'lang_changed': 0, 'no_main_row': 0}
    by_monster = {}
    for row in main_rows:
        by_monster.setdefault(row[0], []).append(row)
    for mobid in sorted(known_ids):
        if mobid not in by_monster:
            counts['no_main_row'] += 1
            continue
        for row in by_monster[mobid]:
            row = list(row)
            official = lang_grades.get(mobid, {}).get(row[1])
            if official is not None:
                lang_row = list(row)
                lang_row[2] = official['level']
                for index, key in ((3, 'lp'), (4, 'ap'), (5, 'mp')):
                    if official.get(key) is not None:
                        lang_row[index] = official[key]
                lang_row[6:13] = [official['ap_dodge'], official['mp_dodge'], official['earth'],
                                  official['air'], official['fire'], official['water'],
                                  official['neutral']]
                for index in (4, 5):
                    if lang_row[index] is not None and lang_row[index] < 0:
                        lang_row[index] = None
                if lang_row != row:
                    counts['lang_changed'] += 1
                row = lang_row
            rows.append(tuple(row))
            counts['reused'] += 1
    return rows, counts


GRADES_TABLE = """
CREATE TABLE monster_grades (
    monster_ankama_id INTEGER NOT NULL,
    grade INTEGER NOT NULL,
    level INTEGER,
    life_points INTEGER,
    action_points INTEGER,
    movement_points INTEGER,
    ap_dodge INTEGER,
    mp_dodge INTEGER,
    earth_resistance INTEGER,
    air_resistance INTEGER,
    fire_resistance INTEGER,
    water_resistance INTEGER,
    neutral_resistance INTEGER,
    PRIMARY KEY (monster_ankama_id, grade)
)
"""


def client_grade_rows(lang_grades, current_rows, known_ids):
    """(rows of the lang for the known monsters, ids of the ones it gives no life points and that keep their rows)."""
    current = {}
    for row in current_rows:
        current.setdefault(row[0], []).append(tuple(row))
    rows, kept = [], []
    for mobid in sorted(known_ids):
        filled = [(grade, fields) for grade, fields in sorted(lang_grades.get(mobid, {}).items())
                  if fields['level'] and fields['lp']]
        if not filled and mobid in current:
            rows.extend(current[mobid])
            kept.append(mobid)
        for grade, fields in filled:
            ap, mp = (None if fields[key] is None or fields[key] < 0 else fields[key] for key in ('ap', 'mp'))
            rows.append((mobid, grade, fields['level'], fields['lp'], ap, mp, fields['ap_dodge'], fields['mp_dodge'],
                         fields['earth'], fields['air'], fields['fire'], fields['water'], fields['neutral']))
    return rows, kept


def stored_grade_rows(db_path):
    if not os.path.exists(db_path):
        return []
    conn = sqlite3.connect(db_path)
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'monster_grades'").fetchone():
            return []
        return conn.execute('SELECT * FROM monster_grades').fetchall()
    finally:
        conn.close()


def store_client_grades(previous=None):
    """Main's grades from its own lang, no Solomonk request; `previous` is the database of before a rebuild."""
    lang_grades = read_lang_grades(os.path.join(CURRENT_DIR, 'retro_raw', 'monsters_fr.json'))
    current_rows = stored_grade_rows(previous or DB_PATH)
    if not current_rows:
        raise SystemExit('no stored grades in %s to keep the monsters without life points from' % (previous or DB_PATH))
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    known_ids = {row[0] for row in cursor.execute('SELECT DISTINCT monster_ankama_id FROM monster_names')}
    rows, kept = client_grade_rows(lang_grades, current_rows, known_ids)
    if len(rows) < len(current_rows) / 2:
        raise SystemExit('only %d grade rows in the lang against %d stored: nothing written' % (len(rows), len(current_rows)))
    cursor.execute('DROP TABLE IF EXISTS monster_grades')
    cursor.execute(GRADES_TABLE)
    cursor.executemany('INSERT INTO monster_grades VALUES (%s)' % ','.join('?' * 13), rows)
    conn.commit()
    conn.close()
    print('stored %d grade rows from the lang, %d monsters without life points there keep theirs: %s'
          % (len(rows), len(kept), kept))
    from store_item_obtainment import _save_db_to_dump
    _save_db_to_dump(DB_PATH, 'retro')
    print('retro dump refreshed')
    return 0


def store_release_grades(release):
    """The grades of a release: main's rows, no Solomonk request, the release's lang over them."""
    key = retro_release.version_key(release)
    db_path = str(retro_release.db_path(release))
    lang_grades = read_lang_grades(str(retro_release.raw_dir(release) / 'monsters_fr.json'))
    main = sqlite3.connect(DB_PATH)
    columns = [row[1] for row in main.execute('PRAGMA table_info(monster_grades)')]
    schema = main.execute("SELECT sql FROM sqlite_master WHERE name = 'monster_grades'").fetchone()[0]
    main_rows = main.execute('SELECT * FROM monster_grades ORDER BY monster_ankama_id, grade').fetchall()
    main.close()
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    known_ids = {row[0] for row in cursor.execute('SELECT DISTINCT monster_ankama_id FROM monster_names')}
    rows, counts = release_grade_rows(main_rows, lang_grades, known_ids)
    cursor.execute('DROP TABLE IF EXISTS monster_grades')
    cursor.execute(schema)
    cursor.executemany('INSERT INTO monster_grades VALUES (%s)' % ','.join('?' * len(columns)), rows)
    conn.commit()
    conn.close()
    retro_release.notice(
        'monster grades: Solomonk is not asked for the %s; %d grade rows of main reused for %d monsters, '
        '%d rows took a level, dodge or resistance from the %s lang, %d %s monsters have no main row'
        % (release, counts['reused'], len({row[0] for row in rows}), counts['lang_changed'], release,
           counts['no_main_row'], key))
    sys.path.insert(0, CURRENT_DIR)
    from store_item_obtainment import _save_db_to_dump
    _save_db_to_dump(db_path, key)
    print('%s dump refreshed' % key)
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--delay', type=float, default=0.5)
    parser.add_argument('--max-pages', type=int, default=200)
    parser.add_argument('--from-client', action='store_true',
                        help="main's grades from its own lang, nothing asked from Solomonk")
    parser.add_argument('--previous', metavar='DB',
                        help='with --from-client: the database saved before the rebuild, for the monsters the lang lacks')
    retro_release.add_release_argument(parser)
    args = parser.parse_args()
    if retro_release.is_beta(args.release):
        return store_release_grades(args.release)
    if args.from_client:
        return store_client_grades(args.previous)

    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [('User-Agent', USER_AGENT), ('Accept-Language', 'fr')]
    with opener.open(SEARCH_PAGE, timeout=60) as resp:
        resp.read()

    # The raw is not committed: the pipeline's lang/download-fr step fetches it.
    lang_path = os.path.join(CURRENT_DIR, 'retro_raw', 'monsters_fr.json')
    lang_grades = read_lang_grades(lang_path)

    stats = {}
    page = 0
    empty_streak = 0
    while page < args.max_pages:
        html = fetch_page(opener, page * BATCH)
        if html is None:
            # The endpoint answers empty intermittently mid-crawl.
            empty_streak += 1
            if empty_streak > 2:
                break
            time.sleep(2.0)
            continue
        empty_streak = 0
        collect(html, stats)
        page += 1
        time.sleep(args.delay)
    print('collected stats for %d monsters over %d pages' % (len(stats), page))

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    known_ids = {row[0] for row in cursor.execute(
        'SELECT DISTINCT monster_ankama_id FROM monster_names')}
    cursor.execute('DROP TABLE IF EXISTS monster_grades')
    cursor.execute(GRADES_TABLE)
    stored = matched = 0
    official_hp = disagreements = empty = 0
    for mobid, per_stat in sorted(stats.items()):
        if mobid not in known_ids:
            continue
        matched += 1
        grades = set()
        for ranks in per_stat.values():
            grades.update(ranks)
        for grade in sorted(grades):
            def val(key):
                return per_stat.get(key, {}).get(grade)
            official = lang_grades.get(mobid, {}).get(grade)
            if official is not None:
                hp_ap_mp = []
                for lang_key, solomonk_key in (('lp', 'vita'), ('ap', 'pa'),
                                               ('mp', 'pm')):
                    lang_value = official.get(lang_key)
                    solomonk_value = val(solomonk_key)
                    if lang_value is None:
                        hp_ap_mp.append(solomonk_value)
                        continue
                    official_hp += 1
                    hp_ap_mp.append(lang_value)
                    if (solomonk_value is not None
                            and solomonk_value != lang_value):
                        disagreements += 1
                        print('  overlap mismatch: monster %d grade %d %s: '
                              'lang %s vs solomonk %s'
                              % (mobid, grade, lang_key, lang_value,
                                 solomonk_value))
                row = (mobid, grade, official['level'], hp_ap_mp[0],
                       hp_ap_mp[1], hp_ap_mp[2], official['ap_dodge'],
                       official['mp_dodge'], official['earth'],
                       official['air'], official['fire'], official['water'],
                       official['neutral'])
            else:
                row = (mobid, grade, val('level'), val('vita'), val('pa'),
                       val('pm'), val('pct_pa'), val('pct_pm'),
                       val('pct_earth'), val('pct_air'), val('pct_fire'),
                       val('pct_water'), val('pct_neutral'))
            # The grade set is the union over every stat, so a grade that only
            # `level` knows about produced a row with no life points. Tofu Royal
            # ended up with a sixth grade at 0 hp, which dragged its published
            # range down to 0-5000 instead of 4600-5000. A row we cannot fill
            # is worse than no row.
            if not row[2] or not row[3]:
                empty += 1
                continue
            # A negative AP or MP is the client's way of saying a creature does
            # not move, not a value a player ever sees. Store the absence and
            # let the page print a dash.
            row = list(row)
            for i in (4, 5):
                if row[i] is not None and row[i] < 0:
                    row[i] = None
            cursor.execute(
                'INSERT OR REPLACE INTO monster_grades VALUES '
                '(?,?,?,?,?,?,?,?,?,?,?,?,?)', row)
            stored += 1
    conn.commit()
    conn.close()
    print('stored %d grade rows for %d retro monsters '
          '(%d dropped: no level or life points)' % (stored, matched, empty))

    # The pipeline's load-db rebuilds the db from the dump.
    sys.path.insert(0, CURRENT_DIR)
    from store_item_obtainment import _save_db_to_dump
    _save_db_to_dump(DB_PATH, 'retro')
    print('retro dump refreshed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
