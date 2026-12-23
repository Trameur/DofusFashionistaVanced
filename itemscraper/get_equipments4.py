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

import argparse
import io
import json
import os
import re
import sys
from pathlib import Path

import requests
from PIL import Image, ImageChops, ImageStat
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

try:
    from itemscraper import image_guard
except ImportError:
    import image_guard

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'fashionistapulp'))

from fashionistapulp.fashion_util import normalize_name, safe_icon_name

# One aborted TLS handshake used to take the whole step down; a timeout and retries keep the run going
REQUEST_TIMEOUT = 30

# Dofus 2's art is on Ankama's own CDN, under the icon id that the dofusdude
# mirror's urls carry (/img/item/6007-200.png). Same drawing, first hand; the
# mirror stays as the fallback.
ANKAMA_CDN = 'https://static.ankama.com/'
ANKAMA_DOFUS2_ICON = ANKAMA_CDN + 'dofus/www/game/items/200/%s.png'
MIRROR_ICON_ID = re.compile(r'/img/item/(\d+)(?:-\d+)?\.png$')


def source_urls(item, game_version):
    """The urls to try for an item's picture, first hand first."""
    urls = []
    if game_version == 'dofus2':
        match = MIRROR_ICON_ID.search(item.get('image_url') or '')
        if match:
            urls.append(ANKAMA_DOFUS2_ICON % match.group(1))
    for url in (item.get('image_url'), item.get('image_url_fallback')):
        if url and url not in urls:
            urls.append(url)
    return urls


_SIZED_ICON = re.compile(r'/img/item/(\d+)-(\d+)\.png$')
LOCAL_ICON_SCALES = {'128': '2x', '64': '1x'}


def local_icon(item, folder):
    """The picture of an item in a doduda image export (2x/<icon>.png for the -128 url), or None."""
    for url in (item.get('image_url'), item.get('image_url_fallback')):
        match = _SIZED_ICON.search(url or '')
        if not match:
            continue
        icon_id, size = match.groups()
        candidates = [Path(folder) / f'{icon_id}-{size}.png']
        if size in LOCAL_ICON_SCALES:
            candidates.insert(0, Path(folder) / LOCAL_ICON_SCALES[size] / f'{icon_id}.png')
        for path in candidates:
            if path.is_file():
                return path.read_bytes()
    return None


def sanitize_filename(name):
    # The runtime looks icons up under safe_icon_name(normalize_name(item)),
    # so the files must be written under that exact name.
    return safe_icon_name(normalize_name(name))


def make_session():
    """One connection for the whole run, retried when it drops."""
    session = requests.Session()
    retry = Retry(total=3, connect=3, read=3, backoff_factor=1,
                  status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=('GET',))
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('https://', adapter)
    session.mount('http://', adapter)
    return session


def images_differ(existing_path, new_content, threshold=0.01):
    """Return True if the difference between images exceeds the threshold."""
    if not os.path.exists(existing_path):
        return True
    try:
        with Image.open(existing_path) as old_img, Image.open(io.BytesIO(new_content)) as new_img:
            old_converted = old_img.convert('RGBA')
            new_converted = new_img.convert('RGBA')
            if old_converted.size != new_converted.size:
                return True
            diff = ImageChops.difference(old_converted, new_converted)
            stat = ImageStat.Stat(diff)
            total_components = diff.size[0] * diff.size[1] * len(diff.getbands())
            diff_ratio = sum(stat.sum) / (255 * total_components)
            return diff_ratio > threshold
    except Exception as exc:
        print(f"Image comparison failed for {existing_path}: {exc}. Overwriting.")
        return True


def fetch_image(session, url):
    try:
        response = session.get(url, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        print(f"Failed to download {url}: {exc}")
        return None, True
    if response.status_code != 200:
        # The source is up and has nothing there: item 1332 answers 404 on
        # both Dofus 3 and the beta. That never failed a run before, and it
        # must not now, or every run reads FAILED and nobody looks any more.
        print(f"Failed to download {url}: HTTP {response.status_code}")
        return None, False
    return response.content, False


def store_image(new_content, filename, threshold=0.01):
    if not images_differ(filename, new_content, threshold):
        print(f"Skipping {filename}: change below {threshold * 100:.2f}%.")
        return False
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    return image_guard.write_bytes(filename, new_content)


def download_image(url, filename, threshold=0.01, session=None):
    new_content, _ = fetch_image(session or make_session(), url)
    if new_content is None:
        return False
    return store_image(new_content, filename, threshold)


def main():
    parser = argparse.ArgumentParser(description="Download Dofus item images")
    parser.add_argument("--game-version", default="dofus3",
                        help="Game version (dofus3, beta, retro, touch). Default: dofus3")
    parser.add_argument("--input-file", default=None,
                        help="Path to transformed_equipment.json (default: ./transformed_equipment.json)")
    parser.add_argument("--local-icons", metavar="DIR", default=None,
                        help="doduda image export (img/item, with 1x and 2x) read before any download")
    parser.add_argument("--first-hand", action="store_true",
                        help="ask only Ankama's CDN for the pictures --local-icons lacks, never the mirror")
    args = parser.parse_args()

    game_version = args.game_version
    input_file = args.input_file or os.path.join(os.path.dirname(__file__), 'transformed_equipment.json')

    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    current_directory = os.path.dirname(os.path.abspath(__file__))
    # dofus3 and touch share the root items/ directory.
    version_subdir = '' if game_version in ('dofus3', 'touch') else game_version + '/'

    target_directories = [
        os.path.join(current_directory, '../fashionsite/staticfiles/chardata/'),
        os.path.join(current_directory, '../fashionsite/chardata/static/chardata/'),
    ]

    session = make_session()
    total = len(data)
    count = 0
    missing = 0
    failed = 0
    local = 0
    last_percentage = -1
    print(f"Total images to download: {total}")
    for item in data:
        image_url = item.get('image_url')
        if image_url:
            original_name = f"{item['name_en']}.png"
            sanitized_name = f"{sanitize_filename(item['name_en'])}.png"
            if original_name != sanitized_name:
                print(f"Filename modified: {original_name} -> {sanitized_name}")

            # Both directories hold the same file, so it is fetched once. The
            # next url is another source or another size of the same artwork
            # (see image_url_fallback in get_equipments2.py), tried only when
            # this one answered without it: a dropped connection fails the item.
            new_content, connection_failed = None, False
            if args.local_icons:
                new_content = local_icon(item, args.local_icons)
                if new_content is not None:
                    local += 1
            if new_content is None:
                urls = source_urls(item, game_version)
                for url in [url for url in urls if url.startswith(ANKAMA_CDN)] if args.first_hand else urls:
                    new_content, connection_failed = fetch_image(session, url)
                    if new_content is not None or connection_failed:
                        break
            if new_content is None:
                if connection_failed:
                    failed += 1
                else:
                    missing += 1
            else:
                for target_directory in target_directories:
                    _MOUNT_TYPES = ('Petsmount', 'Pet', 'Dragoturkey', 'Seemyool', 'Rhineetle',
                                    'Dragodinde', 'Muldo', 'Volkorne', 'Mount')
                    type_subdir = "pets/" if any(t in item.get('w_type', '') for t in _MOUNT_TYPES) else "items/"
                    directory = os.path.join(target_directory, type_subdir, version_subdir)
                    filename = os.path.join(directory, sanitized_name)
                    store_image(new_content, filename)

            count += 1
            percentage = int((count / total) * 100)
            if percentage > last_percentage:
                print(f"Progress: {percentage}%")
                last_percentage = percentage

    if args.local_icons:
        print(f"{local} of {total} images read from {args.local_icons}")
    if missing:
        print(f"{missing} of {total} images are not at the source.")
    if failed:
        print(f"{failed} of {total} images could not be downloaded.")
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
