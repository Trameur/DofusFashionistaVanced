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

"""Download monster artwork as WebP files named by Ankama ID.

Usage: python download_monster_images.py [--game-version dofus3|dofus2|touch]
"""

import argparse
import hashlib
import io
import json
import os
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor

import requests
from PIL import Image

import touch_channels

try:
    from itemscraper import image_guard
except ImportError:
    import image_guard

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(CURRENT_DIR)

DB_PATHS = [
    os.path.join(ROOT, 'fashionistapulp', 'fashionistapulp', 'items.db'),
    os.path.join(ROOT, 'fashionistapulp', 'fashionistapulp', 'items_beta.db'),
]
TOUCH_DB_PATHS = [
    os.path.join(ROOT, 'fashionistapulp', 'fashionistapulp', 'items_touch.db'),
]
DOFUS2_DB_PATHS = [
    os.path.join(ROOT, 'fashionistapulp', 'fashionistapulp', 'items_dofus2.db'),
]
# DofusDB artwork filenames use gfxId.
DOFUSDB_MONSTERS_URL = 'https://api.dofusdb.fr/monsters?%%24limit=%d&%%24skip=%d'
PAGE_SIZE = 50
TOUCH_CONFIG_URL = touch_channels.config_url('login')
TOUCH_FALLBACK_ASSETS_URL = ('https://dofustouch.cdn.ankama.com/assets/'
                             '3.2.4_sF,kf0I9t9aOjYb3X_EPiZJZYCo.brI5')
SIZE = 96


def target_dirs(version_subdir=''):
    parts = ['monsters'] + ([version_subdir] if version_subdir else []) + ['96']
    return [
        os.path.join(ROOT, 'fashionsite', 'chardata', 'static', 'chardata', *parts),
        os.path.join(ROOT, 'fashionsite', 'staticfiles', 'chardata', *parts),
    ]


def monster_ids(db_paths):
    ids = set()
    for db_path in db_paths:
        if not os.path.exists(db_path):
            continue
        con = sqlite3.connect(db_path)
        try:
            rows = con.execute(
                'SELECT DISTINCT monster_ankama_id FROM monster_names').fetchall()
        except sqlite3.OperationalError:
            rows = []
        con.close()
        ids.update(r[0] for r in rows)
    return ids


def image_urls(session):
    """Map monster IDs to DofusDB artwork URLs."""
    urls = {}
    skip = 0
    while True:
        resp = session.get(DOFUSDB_MONSTERS_URL % (PAGE_SIZE, skip), timeout=60)
        resp.raise_for_status()
        rows = resp.json().get('data', [])
        if not rows:
            break
        for row in rows:
            if row.get('id') is not None and row.get('img'):
                urls[row['id']] = row['img']
        skip += PAGE_SIZE
    return urls


def client_pictures(folder):
    """Map monster IDs to existing artwork paths in a client export."""
    with open(os.path.join(folder, 'monsters.json'), encoding='utf-8') as fh:
        rows = [row['data'] for row in json.load(fh)['references']['RefIds'] if row.get('data')]
    paths = {row['id']: os.path.join(folder, 'img', 'monster', '2x', '%d.png' % row['gfxId']) for row in rows}
    return {monster_id: path for monster_id, path in paths.items() if os.path.exists(path)}


# The question mark the Dofus 2 client files under the training dummies
DOFUS2_PLACEHOLDER_SHA256 = '07b7bd26c722289d7547e772cf5ecbadd125767ffc5a85caa883fc2ccc49e907'


def _is_dofus2_placeholder(path):
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest() == DOFUS2_PLACEHOLDER_SHA256


def dofus2_client_pictures(folder):
    """Map monster IDs to artwork paths: the Dofus 2 client names its pictures by monster ID."""
    pictures = os.path.join(folder, 'img', 'monster')
    paths = {int(name[:-4]): os.path.join(pictures, name) for name in os.listdir(pictures)
             if name.endswith('.png') and name[:-4].isdigit()}
    return {monster_id: path for monster_id, path in paths.items() if not _is_dofus2_placeholder(path)}


def fetch_one(session, monster_id, url, dirs):
    name = '%d.webp' % monster_id
    stored = [os.path.join(d, name) for d in dirs if os.path.exists(os.path.join(d, name))]
    if stored:
        for directory in dirs:
            path = os.path.join(directory, name)
            if path not in stored:
                image_guard.copy(stored[0], path)
        return 'skip'
    if not url:
        return 'missing'
    if session is None:
        with open(url, 'rb') as fh:
            content = fh.read()
    else:
        try:
            resp = session.get(url, timeout=30)
        except requests.RequestException:
            return 'error'
        if resp.status_code != 200 or not resp.content:
            return 'missing'
        content = resp.content
    try:
        image = Image.open(io.BytesIO(content))
        image.thumbnail((SIZE, SIZE), Image.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, 'WEBP', quality=82, method=6)
    except Exception:
        return 'error'
    for directory in dirs:
        image_guard.write_bytes(os.path.join(directory, name), buffer.getvalue())
    return 'ok'


def monsters_not_in_login(ids):
    path = os.path.join(touch_channels.raw_dir(touch_channels.DEFAULT_CHANNEL), 'Monsters_fr.json')
    try:
        with open(path, encoding='utf-8') as fh:
            known = {int(key) for key in json.load(fh)}
    except (OSError, ValueError):
        return list(ids)
    return [mid for mid in ids if mid not in known]


def touch_image_urls(session, ids, channel=touch_channels.DEFAULT_CHANNEL):
    try:
        assets = session.get(touch_channels.config_url(channel), timeout=30).json().get('assetsUrl')
    except Exception:
        assets = None
    assets = assets or TOUCH_FALLBACK_ASSETS_URL
    return {mid: '%s/gfx/monsters/%d.png' % (assets, mid) for mid in ids}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--game-version', default='dofus3',
                        choices=['dofus3', 'dofus2', 'touch'])
    parser.add_argument('--workers', type=int, default=8)
    parser.add_argument('--client-dir', metavar='DIR',
                        help='dofus3, dofus2: read the pictures in our own client extraction, ask nothing from DofusDB')
    touch_channels.add_channel_argument(parser)
    args = parser.parse_args()
    if args.client_dir and args.game_version not in ('dofus3', 'dofus2'):
        parser.error('--client-dir only applies to --game-version dofus3 or dofus2')
    if args.game_version == 'dofus2' and not args.client_dir:
        parser.error('--game-version dofus2 needs --client-dir')
    if args.channel != touch_channels.DEFAULT_CHANNEL and args.game_version != 'touch':
        parser.error('--channel early only applies to --game-version touch')

    subdir = {'touch': touch_channels.static_subdir(args.channel), 'dofus2': 'dofus2'}.get(args.game_version, '')
    dirs = target_dirs(subdir)
    for directory in dirs:
        os.makedirs(directory, exist_ok=True)

    db_paths = {'touch': TOUCH_DB_PATHS, 'dofus2': DOFUS2_DB_PATHS}.get(args.game_version, DB_PATHS)
    if args.game_version == 'touch' and args.channel != touch_channels.DEFAULT_CHANNEL:
        db_paths = [path.replace('items_touch.db', 'items_%s.db' % subdir) for path in db_paths]
    ids = sorted(monster_ids(db_paths))
    if args.game_version == 'touch' and args.channel != touch_channels.DEFAULT_CHANNEL:
        ids = monsters_not_in_login(ids)
    print('monsters to check: %d' % len(ids))
    session = requests.Session()
    session.headers['User-Agent'] = 'Mozilla/5.0 (DofusFashionista asset sync)'

    if args.game_version == 'touch':
        urls = touch_image_urls(session, ids, args.channel)
        print('touch cdn candidates: %d (missing ones just 403/404)' % len(urls))
    elif args.client_dir:
        read = dofus2_client_pictures if args.game_version == 'dofus2' else client_pictures
        session, urls = None, read(args.client_dir)
        print('the client has a picture for %d monsters' % len(urls))
    else:
        urls = image_urls(session)
        print('dofusdb knows artwork for %d monsters' % len(urls))

    counts = {'ok': 0, 'skip': 0, 'missing': 0, 'error': 0}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(
                lambda mid: fetch_one(session, mid, urls.get(mid), dirs), ids):
            counts[result] += 1
            done = sum(counts.values())
            if done % 500 == 0:
                print('  %d/%d (%s)' % (done, len(ids), counts))
    print('done: %s' % counts)
    return 0 if counts['error'] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
