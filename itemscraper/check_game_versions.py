#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What each Dofus version is running, from its own source; exits 1 if item data moved or an official update list is ahead of our labels: python itemscraper/check_game_versions.py [--updates touch=1.75 retro=1.49]."""
from __future__ import annotations

import hashlib
import http.client
import http.cookiejar
import json
import os
import re
import sys
import urllib.request
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cytrus_cdn
import touch_channels

TOUCH_CONFIG = touch_channels.config_url('login') + '?lang=fr'
TAGS = 'https://api.github.com/repos/dofusdude/%s/tags'
DOFUSDUDE_REPOS = (('dofus3', 'dofus3-main'), ('beta', 'dofus3-beta'))
USER_AGENT = 'Dofus Fashionista version watch'
BROWSER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                 '(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36')

UPDATE_LISTS = {
    'dofus3': 'https://www.dofus.com/fr/mmorpg/actualites/maj',
    'retro': 'https://www.dofus-retro.com/fr/mmorpg/actualites/maj',
    'touch': 'https://www.dofus-touch.com/fr/mmorpg/actualites/maj',
}
UPDATE_ENTRY = re.compile(r'\bM[AÀ]J\s*(\d+\.\d+)(?![.\d])', re.IGNORECASE)
PATCH = re.compile(r'\d+\.\d+')


def _json(url, timeout=120):
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def cytrus_version(game_version, raw=None):
    """Strips the client generation prefix."""
    raw = raw or cytrus_cdn.get_version(game_version)
    return raw.split('_', 1)[-1] if '_' in raw else raw


def retro_lang_root(manifest=None, release='retro'):
    """The lang root named by the config.xml of the live Retro client of a release."""
    from download_retro_langs import lang_root
    if release == 'retro':
        return lang_root(manifest=manifest)
    return lang_root(release, manifest=manifest)


def stamp_order(text):
    """The leading dotted number of a stamp such as 3.4.3_hash or 1.50.0.5770.137-36058be, as a tuple."""
    match = re.match(r'\d+(?:\.\d+)*', text or '')
    return tuple(int(part) for part in match.group(0).split('.')) if match else ()


def static_data_id(root):
    """The number of the static-data folder a Retro lang root sits in, 0 when it names none."""
    match = re.search(r'/static-data/(\d+)/', root or '')
    return int(match.group(1)) if match else 0


def retro_beta_live():
    """(build, lang root, lang versions) of the Retro beta release as cytrus serves it now."""
    raw = cytrus_cdn.get_version('retrobeta')
    manifest = cytrus_cdn.download_manifest('retrobeta', version=raw)
    root = retro_lang_root(manifest, 'retrobeta')
    return cytrus_version('retrobeta', raw), root, retro_lang_versions(root)


def retro_lang_versions(root=None):
    """{category: version} for the lang files the item pipeline reads."""
    import fashionista_version as ours
    from download_retro_langs import fetch_manifest
    live = fetch_manifest('fr', root)
    return {name: str(live.get(name, 'missing'))
            for name in ours.WATCHED_RETRO_LANG}


# The four clip families the Retro renderers actually read, and nothing else.
# sprites/accessories/ and sprites/chevauchor/ are deliberately out: both moved
# in 1.49.0 and 1.49.1, and no renderer here reads them.
RETRO_ASSET_FAMILIES = (
    ('items', re.compile(
        r'^resources/app/retroclient/clips/items/\d+/\d+\.swf$')),
    ('spells', re.compile(
        r'^resources/app/retroclient/clips/spells/icons/up/\d+\.swf$')),
    ('artworks', re.compile(
        r'^resources/app/retroclient/clips/artworks/big/\d+\.swf$')),
    ('sprites', re.compile(
        r'^resources/app/retroclient/clips/sprites/\d+\.swf$')),
)


def retro_asset_entries(version=None, manifest=None):
    """{name: "hash size"} for every Retro clip this site renders; a fixed sample of nine names could not see a moved or added clip"""
    if manifest is None:
        manifest = cytrus_cdn.download_manifest('retro', version=version)
    out = {}
    for fragment, name, size, digest in cytrus_cdn.iter_entries(manifest):
        if fragment != 'classic':
            continue
        for _family, pattern in RETRO_ASSET_FAMILIES:
            if pattern.match(name):
                out[name] = '%s %d' % (digest, size)
                break
    return out


def retro_asset_digest(entries):
    lines = ''.join('%s %s' % (name, entries[name]) + chr(10)
                    for name in sorted(entries))
    return hashlib.sha1(lines.encode('utf-8')).hexdigest()


def retro_asset_family(name):
    for family, pattern in RETRO_ASSET_FAMILIES:
        if pattern.match(name):
            return family
    return 'other'


def retro_asset_diff(previous, current):
    """{family: {added, removed, changed}} between two entry sets."""
    report = {}
    for name in set(previous) | set(current):
        family = retro_asset_family(name)
        bucket = report.setdefault(
            family, {'added': [], 'removed': [], 'changed': []})
        if name not in previous:
            bucket['added'].append(name)
        elif name not in current:
            bucket['removed'].append(name)
        elif previous[name] != current[name]:
            bucket['changed'].append(name)
    return {family: bucket for family, bucket in report.items()
            if bucket['added'] or bucket['removed'] or bucket['changed']}


def touch_assets():
    url = _json(TOUCH_CONFIG).get('assetsUrl', '')
    return url.rsplit('/', 1)[-1] if url else ''


def touch_early_assets():
    """The assets bundle Touch's early channel serves."""
    url = touch_channels.read_config('early').get('assetsUrl', '')
    return url.rstrip('/').rsplit('/', 1)[-1] if url else ''


def second_opinion(live):
    """Prints dofusdude's last tag beside Ankama's build; an answer that differs or never comes moves nothing."""
    for name, repo in DOFUSDUDE_REPOS:
        try:
            tag = _json(TAGS % repo, timeout=20)[0]['name']
        except Exception as exc:
            print('%-8s tag  not read (%s), second opinion only' % (name, exc))
            continue
        print('%-8s tag  %-40s %s, second opinion only'
              % (name, tag, 'same build' if tag == live[name] else 'another build'))


def staged_status(older, same):
    return 'ok' if same else 'OLDER, not imported' if older else 'MOVED'


def check_touch_beta(ours):
    """Prints the early bundle against the one Touch Beta was built from; returns what moved."""
    try:
        live = touch_early_assets()
        if not live:
            raise ValueError('the early config names no assets bundle')
    except Exception as exc:
        print('%-8s ours %-40s live UNREACHABLE (%s)' % ('touchbeta', ours.WATCHED_TOUCH_BETA_ASSETS, exc))
        return []
    watched = ours.WATCHED_TOUCH_BETA_ASSETS
    status = staged_status(stamp_order(live) < stamp_order(watched), live == watched)
    print('%-8s ours %-40s live %-40s %s   (public number %s)'
          % ('touchbeta', watched, live, status, ours.FASHIONISTA_TOUCHBETA_VERSION))
    if status != 'MOVED':
        return []
    print('touchbeta moved: update_all.py --versions touchbeta imports it and sets WATCHED_TOUCH_BETA_ASSETS')
    return [('touchbeta', live)]


def check_retro_beta(ours):
    """Prints the beta release against the one Retro Beta was built from; returns what moved."""
    try:
        build, root, lang = retro_beta_live()
    except Exception as exc:
        print('%-8s build %-40s live UNREACHABLE (%s)' % ('retrobeta', ours.WATCHED_RETROBETA_BUILD, exc))
        return []
    live_order = (stamp_order(build), static_data_id(root))
    watched_order = (stamp_order(ours.WATCHED_RETROBETA_BUILD), static_data_id(ours.WATCHED_RETROBETA_LANG_ROOT))
    status = staged_status(live_order < watched_order,
                           (build, root, lang) == (ours.WATCHED_RETROBETA_BUILD, ours.WATCHED_RETROBETA_LANG_ROOT,
                                                   ours.WATCHED_RETROBETA_LANG))
    print('%-8s build %-40s live %-40s %s   (static-data %s -> %s)'
          % ('retrobeta', ours.WATCHED_RETROBETA_BUILD, build, status, watched_order[1], live_order[1]))
    if status != 'MOVED':
        return []
    lang_moved = sorted(name for name, version in lang.items() if version != ours.WATCHED_RETROBETA_LANG.get(name))
    if lang_moved:
        print('retrobeta lang categories moved: ' + ', '.join(lang_moved))
    print('retrobeta moved: update_all.py --versions retrobeta imports it and sets WATCHED_RETROBETA_BUILD, '
          'WATCHED_RETROBETA_LANG_ROOT and WATCHED_RETROBETA_LANG')
    return [('retrobeta', build)]


def patch_key(patch):
    return tuple(int(part) for part in patch.split('.'))


class _MainListLinks(HTMLParser):
    """(href, text) of every link inside <main>; the correctifs sit in <aside>."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.href = None
        self.text = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == 'main':
            self.depth += 1
        elif tag == 'a' and self.depth:
            self.href = dict(attrs).get('href') or ''
            self.text = []

    def handle_endtag(self, tag):
        if tag == 'main':
            self.depth = max(0, self.depth - 1)
        elif tag == 'a' and self.href is not None:
            self.links.append((self.href, ' '.join(''.join(self.text).split())))
            self.href = None

    def handle_data(self, data):
        if self.href is not None:
            self.text.append(data)


def newest_update(html):
    """(patch, href) of the highest "MAJ x.y" in the page's main list, or None."""
    parser = _MainListLinks()
    parser.feed(html)
    parser.close()
    found = []
    for href, text in parser.links:
        match = UPDATE_ENTRY.search(text)
        if match:
            found.append((patch_key(match.group(1)), match.group(1), href))
    if not found:
        return None
    _key, patch, href = max(found)
    return patch, href


def fetch_update_list(url):
    # Every first visit bounces through account.ankama.com and back with a cookie
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    opener.addheaders = [
        ('User-Agent', BROWSER_AGENT),
        ('Accept', 'text/html,application/xhtml+xml'),
        ('Accept-Language', 'fr-FR,fr;q=0.9'),
    ]
    with opener.open(url, timeout=60) as response:
        charset = response.headers.get_content_charset() or 'utf-8'
        return response.read().decode(charset, 'replace')


def read_update_list(key):
    return newest_update(fetch_update_list(UPDATE_LISTS[key]))


def our_patches():
    """{key: (label patch, last PATCH_TIMELINE patch)} for the versions with an update list."""
    import fashionista_version as ours
    labels = {'dofus3': ours.FASHIONISTA_VERSION,
              'retro': ours.FASHIONISTA_RETRO_VERSION,
              'touch': ours.FASHIONISTA_TOUCH_VERSION}
    return {key: ('.'.join(label.split('.')[:2]), ours.PATCH_TIMELINE[key][-1][1])
            for key, label in labels.items()}


def updates_behind(newest, ours=None):
    """{key: (newest, label patch, started patch)} where either of ours is older."""
    ours = our_patches() if ours is None else ours
    behind = {}
    for key, patch in newest.items():
        label, started = ours[key]
        if patch_key(patch) > min(patch_key(label), patch_key(started)):
            behind[key] = (patch, label, started)
    return behind


def report_updates(newest, where=None):
    """Prints one line per list and returns the (name, patch) pairs that need a look."""
    ours = our_patches()
    behind = updates_behind(newest, ours)
    flagged = []
    for key in sorted(newest):
        label, started = ours[key]
        print('%-8s update MAJ %-6s label %-6s started %-6s %s%s'
              % (key, newest[key], label, started,
                 'NEWER' if key in behind else 'ok',
                 '   (%s)' % where[key] if where and key in where else ''))
        if key not in behind:
            continue
        flagged.append(('%s update' % key, newest[key]))
        if key == 'dofus3':
            print('  update_all.py --versions dofus3 imports it from the client and '
                  'moves the label and PATCH_TIMELINE')
        else:
            print('  re-scrape with update_data_%s.py, then set its label and '
                  'PATCH_TIMELINE by hand' % key)
    return flagged


def check_update_lists():
    newest, where, flagged = {}, {}, []
    for key, url in UPDATE_LISTS.items():
        reason = 'no MAJ entry in its main list'
        try:
            found = read_update_list(key)
        except (OSError, http.client.HTTPException) as exc:
            found, reason = None, exc
        if found is None:
            print('%-8s update list UNREADABLE (%s): read %s in the browser, '
                  'then --updates %s=x.y' % (key, reason, url, key))
            flagged.append(('%s update list' % key, 'unreadable'))
        else:
            newest[key], where[key] = found
    return flagged + report_updates(newest, where)


def updates_from_argv(pairs):
    newest = {}
    for pair in pairs:
        key, _sep, patch = pair.partition('=')
        if key not in UPDATE_LISTS or not PATCH.fullmatch(patch):
            print('expected %s=x.y, got %r' % ('|'.join(UPDATE_LISTS), pair))
            return 2
        newest[key] = patch
    if not newest:
        print('expected at least one %s=x.y' % '|'.join(UPDATE_LISTS))
        return 2
    return 1 if report_updates(newest) else 0


def emit_snapshot():
    entries = retro_asset_entries()
    print('WATCHED_RETRO_ASSET_DIGEST = "%s"' % retro_asset_digest(entries))
    print('WATCHED_RETRO_ASSET_COUNT = %d' % len(entries))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--emit-snapshot' in argv:
        return emit_snapshot()
    if '--updates' in argv:
        return updates_from_argv(argv[argv.index('--updates') + 1:])

    import fashionista_version as ours

    # Touch keeps the same public number across content patches, so it is
    # watched on its asset bundle. Retro is handled below through lang files.
    checks = [
        ('dofus3', ours.FASHIONISTA_VERSION, cytrus_version('dofus3'), None),
        ('beta', ours.FASHIONISTA_BETA_VERSION, cytrus_version('beta'), None),
        ('dofus2', ours.FASHIONISTA_DOFUS2_VERSION, cytrus_version('dofus2'), None),
        ('touch', ours.FASHIONISTA_TOUCH_VERSION, touch_assets(),
         ours.WATCHED_TOUCH_ASSETS),
    ]
    moved = []
    for name, shown, live, watched in checks:
        compared = watched if watched is not None else shown
        same = live == compared
        if not same:
            moved.append((name, live))
        # Print what was compared. Showing the frozen public number beside a
        # different live build, followed by ok, reads as a contradiction.
        print('%-8s ours %-40s live %-40s %s%s'
              % (name, compared, live, 'ok' if same else 'MOVED',
                 '' if watched is None else '   (public number %s)' % shown))

    retro_raw_build = cytrus_cdn.get_version('retro')
    # Downloaded once and passed around: the asset comparison and the diff that
    # names what moved both read it.
    retro_manifest = cytrus_cdn.download_manifest('retro', version=retro_raw_build)
    retro_build = cytrus_version('retro', retro_raw_build)
    print('%-8s build %-40s live %-40s %s   (public number %s; item data watches lang)'
          % ('retro', ours.WATCHED_RETRO_BUILD, retro_build,
             'ok' if retro_build == ours.WATCHED_RETRO_BUILD else 'changed',
             ours.FASHIONISTA_RETRO_VERSION))

    import fashionista_version as watched
    live_root = retro_lang_root(retro_manifest)
    root_moved = live_root != watched.WATCHED_RETRO_LANG_ROOT
    print('%-8s lang root %s %s'
          % ('retro', live_root, 'MOVED' if root_moved else 'ok'))
    if root_moved:
        moved.append(('retro lang root', live_root))
        print('retro lang root MOVED from %s, re-scrape retro and update '
              'WATCHED_RETRO_LANG_ROOT and WATCHED_RETRO_LANG'
              % watched.WATCHED_RETRO_LANG_ROOT)
    live_lang = retro_lang_versions(live_root)
    lang_moved = sorted(name for name, version in live_lang.items()
                        if version != watched.WATCHED_RETRO_LANG[name])
    print('%-8s lang %s'
          % ('retro', ', '.join('%s=%s' % (name, live_lang[name])
                                for name in sorted(live_lang))))
    if lang_moved:
        moved.append(('retro lang', ', '.join(lang_moved)))
        print('retro lang MOVED on %s, re-scrape retro and update '
              'WATCHED_RETRO_LANG' % ', '.join(lang_moved))

    # Unconditionally, and not only when the build moved with the lang data
    # standing still. Gating the image question on the item question silenced
    # it exactly on the content patches where images matter most, and the
    # comparison costs 0.07s on a manifest this script already downloads.
    live_entries = retro_asset_entries(manifest=retro_manifest)
    live_digest = retro_asset_digest(live_entries)
    assets_moved = live_digest != ours.WATCHED_RETRO_ASSET_DIGEST
    print('%-8s assets %s (%d files, digest %s)'
          % ('retro', 'MOVED' if assets_moved else 'ok',
             len(live_entries), live_digest[:8]))
    if assets_moved:
        moved.append(('retro assets', live_digest))
        # Name what moved rather than only that something did. Manifests are
        # version-addressed and Ankama still serves the old ones, so the
        # previous build is one download away and nothing has to be committed
        # to keep a reference copy.
        prefix = retro_raw_build.split('_', 1)[0] + '_' if '_' in retro_raw_build else ''
        try:
            previous = retro_asset_entries(
                version=prefix + ours.WATCHED_RETRO_BUILD)
        except Exception as exc:
            print('  could not read the %s manifest to say what moved (%s)'
                  % (ours.WATCHED_RETRO_BUILD, exc))
        else:
            report = retro_asset_diff(previous, live_entries)
            for family in sorted(report):
                bucket = report[family]
                print('  %-9s +%d -%d ~%d   %s'
                      % (family, len(bucket['added']), len(bucket['removed']),
                         len(bucket['changed']),
                         ', '.join(sorted(bucket['added'] + bucket['changed'])[:3])))
            print('  refresh the Retro images for those families, then run '
                  '--emit-snapshot and paste the two lines it prints')

    moved.extend(check_touch_beta(ours))
    moved.extend(check_retro_beta(ours))
    moved.extend(check_update_lists())
    second_opinion({name: live for name, _shown, live, _watched in checks})

    for name, live in moved:
        if name == 'touch':
            print('after re-scraping %s, set WATCHED_%s_%s = "%s"'
                  % (name, name.upper(),
                     'ASSETS', live))
    if (retro_build != ours.WATCHED_RETRO_BUILD and not root_moved
            and not lang_moved and not assets_moved):
        print('retro build moved but the lang data and all %d rendered clips '
              'are unchanged; no item re-scrape or image refresh required'
              % len(live_entries))
    return 1 if moved else 0


if __name__ == '__main__':
    sys.exit(main())
