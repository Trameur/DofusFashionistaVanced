#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Is every source the versions are built from still giving us data?

A source that answers 200 and parses to nothing is the dangerous case: the
Retro drop rate moved into a span, the parser matched nothing, and the rebuild
that followed emptied five tables while every step printed ok. So each probe
here runs the real parser on a real sample and holds it to a floor, rather than
checking a status code.

    python itemscraper/check_sources.py            # every source
    python itemscraper/check_sources.py --only retro
    python itemscraper/check_sources.py --no-second-opinion
    python itemscraper/check_sources.py --json     # for the loop

Exit code is 1 when a probe of Ankama's own files comes back under its floor.
The community sites are a second opinion: they are printed and never counted.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
import urllib.parse
from urllib.request import Request, urlopen

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
for path in (PROJECT_ROOT, CURRENT_DIR, os.path.join(PROJECT_ROOT, 'fashionistapulp')):
    if path not in sys.path:
        sys.path.append(path)

AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
         '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
TIMEOUT = 60


def _get(url, headers=None, timeout=TIMEOUT):
    request = Request(url, headers=dict({'User-Agent': AGENT}, **(headers or {})))
    with urlopen(request, timeout=timeout) as answer:
        return answer.read().decode('utf-8', 'replace')


def _get_json(url, headers=None, timeout=TIMEOUT):
    return json.loads(_get(url, headers, timeout))


def probe_retro_lang():
    """Ankama's Retro lang CDN, where the item and effect files come from."""
    from download_retro_langs import fetch_manifest
    return len(fetch_manifest('fr')), 'lang categories'


def _client_files(game_version, wanted):
    import cytrus_cdn
    served = {name for _fragment, name in cytrus_cdn.iter_files(cytrus_cdn.download_manifest(game_version))}
    missing = sorted(set(wanted) - served)
    if missing:
        raise ValueError('the client no longer has %s' % ', '.join(missing))
    return len(set(wanted)), 'client files the import reads'


def probe_dofus3_client():
    """The files client_data.py reads, in the client Ankama serves now."""
    import client_data
    return _client_files('dofus3', client_data.client_files())


def probe_beta_client():
    import client_data
    return _client_files('beta', client_data.client_files())


def probe_dofus2_client():
    import client_data_dofus2
    return _client_files('dofus2', client_data_dofus2.client_files())


def probe_retro_lang_drops():
    """The monsterdrops category of the lang, read by the drops script."""
    import get_monsters_retro as scraper
    return len(scraper.lang_drops(scraper._ankama_lang_root())[1]), 'monster drops in the lang'


def probe_retro_drops():
    """One page of the Solomonk bestiary, read by the drop scraper's own regexes."""
    import get_monsters_retro as scraper
    params = {'lang': 'fr', 'Q': '10', 'O': '0', 'T': 'all'}
    params.update(scraper.COLLAPSE)
    payload = _get_json(scraper.AJAX + '?' + urllib.parse.urlencode(params),
                        {'X-Requested-With': 'XMLHttpRequest',
                         'Referer': scraper.REFERER})
    page = payload.get('html', '')
    monsters = len(scraper.TITLE_RE.findall(page))
    drops = len(scraper.DROP_RE.findall(page))
    if monsters < 5:
        return 0, 'monster cards on the first page (found %d)' % monsters
    return drops, 'drops on the first page of 10 monsters'


def probe_retro_set_bonuses_solomonk():
    """The panoplies page, read by the set bonus scraper's own parser."""
    import store_retro_set_bonuses as scraper
    records = scraper.fetch_solomonk_records(report_unmapped=False)
    return len(records), 'sets with bonuses'


def probe_retro_set_bonuses_drt():
    """Dofus Retro Tools, the second source of the community set bonus snapshot."""
    import store_retro_set_bonuses as scraper
    records = scraper.fetch_api_records(report_unmapped=False)
    return len(records), 'sets with bonuses'


def probe_retro_pets():
    """dofux.org, part of the Retro pet feeding caps."""
    import scrape_retro_pet_bonuses as scraper
    return len(scraper._parse_dofux(_get(scraper.DOFUX_URL))), 'pets with bonuses'


def probe_dofus3_items():
    """dofusdude, the source of the Dofus 3 and Beta items."""
    payload = _get_json('https://api.dofusdu.de/dofus3/v1/fr/items/equipment'
                        '?page%5Bsize%5D=50')
    items = payload.get('items') or []
    return len(items), 'items on one page'


def probe_dofus3_sets():
    payload = _get_json('https://api.dofusdu.de/dofus3/v1/fr/sets'
                        '?page%5Bsize%5D=50')
    return len(payload.get('sets') or []), 'sets on one page'


def probe_dofusdb_monsters():
    """DofusDB, the source of the modern monster artwork."""
    payload = _get_json('https://api.dofusdb.fr/monsters?$limit=50')
    return len(payload.get('data') or []), 'monsters on one page'


def probe_beta_items():
    payload = _get_json('https://api.dofusdu.de/dofus3beta/v1/fr/items/equipment'
                        '?page%5Bsize%5D=50')
    return len(payload.get('items') or []), 'items on one page'


def probe_touch_config():
    """The Touch login proxy, which points at the build's data map."""
    import touch_channels
    payload = _get_json(touch_channels.config_url('login') + '?lang=fr')
    urls = [value for value in json.dumps(payload).split('"')
            if value.startswith('http')]
    return len(urls), 'urls in the touch config'


def probe_cytrus():
    """Ankama's Cytrus CDN, where the Retro monster artwork comes from."""
    payload = _get_json('https://cytrus.cdn.ankama.com/cytrus.json')
    return len(payload.get('games') or {}), 'games listed by cytrus'


PROBES = (
    ('retro', 'ankama lang cdn', probe_retro_lang, 20),
    ('retro', 'ankama lang drops', probe_retro_lang_drops, 5000),
    ('retro', 'cytrus cdn', probe_cytrus, 1),
    ('dofus3', 'dofus 3 client', probe_dofus3_client, 30),
    ('beta', 'dofus 3 beta client', probe_beta_client, 30),
    ('dofus2', 'dofus 2 client', probe_dofus2_client, 15),
    ('touch', 'ankama touch config', probe_touch_config, 1),
)

SECOND_OPINIONS = (
    ('retro', 'solomonk drops', probe_retro_drops, 10),
    ('retro', 'solomonk set bonuses', probe_retro_set_bonuses_solomonk, 100),
    ('retro', 'dofusretrotools set bonuses', probe_retro_set_bonuses_drt, 100),
    ('retro', 'dofux pets', probe_retro_pets, 10),
    ('dofus3', 'dofusdude items', probe_dofus3_items, 40),
    ('dofus3', 'dofusdude sets', probe_dofus3_sets, 40),
    ('dofus3', 'dofusdb monsters', probe_dofusdb_monsters, 40),
    ('beta', 'dofusdude items', probe_beta_items, 40),
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--only', help='one game version')
    parser.add_argument('--json', action='store_true',
                        help='machine-readable, for the loop')
    parser.add_argument('--no-second-opinion', action='store_true',
                        help='ask nothing from the community sites')
    args = parser.parse_args(argv)

    probes = [row + (False,) for row in PROBES]
    if not args.no_second_opinion:
        probes += [row + (True,) for row in SECOND_OPINIONS]
    results = []
    for version, name, probe, floor, second in probes:
        if args.only and version != args.only:
            continue
        started = time.time()
        try:
            count, unit = probe()
            ok = count >= floor
            error = ''
        except Exception:                                    # noqa: BLE001
            count, unit, ok = 0, '', False
            error = traceback.format_exc(limit=1).strip().splitlines()[-1]
        results.append({'version': version, 'source': name, 'count': count,
                        'floor': floor, 'unit': unit, 'ok': ok,
                        'second_opinion': second, 'error': error, 'seconds': round(time.time() - started, 1)})

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        print('%-8s %-28s %7s %7s  %s' % ('version', 'source', 'found', 'floor', ''))
        for row in results:
            print('%-8s %-28s %7s %7s  %s%s%s'
                  % (row['version'], row['source'], row['count'], row['floor'],
                     'ok ' if row['ok'] else 'LOW ',
                     row['error'] or row['unit'],
                     ' (second opinion)' if row['second_opinion'] else ''))
        broken = [row for row in results if not row['ok'] and not row['second_opinion']]
        print()
        print('%d source(s) under floor' % len(broken))

    return 1 if any(not row['ok'] and not row['second_opinion'] for row in results) else 0


if __name__ == '__main__':
    sys.exit(main())
