# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Read a public DofusBook build from its link."""

import functools
import json
import re
import urllib.error
import urllib.parse
import urllib.request

# Build ids repeat across hosts: the host alone decides the version
HOSTS = {
    'www.dofusbook.net': 'dofus3',
    'dofusbook.net': 'dofus3',
    'retro.dofusbook.net': 'retro',
    'touch.dofusbook.net': 'touch',
}

# Their short links: one redirect, read and not followed, whose host decides the version
SHORT_HOSTS = ('d-bk.net', 'www.d-bk.net')

_REDIRECT_CODES = (301, 302, 303, 307, 308)

MAX_LOCATION = 2048

# Dofus-Stuffer fansite: DofusBook stuffer link format, Dofus 3 builds
STUFFER_HOSTS = {
    'dofus-stuffer.is-great.net': 'dofus3',
    'www.dofus-stuffer.is-great.net': 'dofus3',
}

# Shares a build in the RoxxSolver norm, in its `build` parameter
ROXX_HOSTS = {
    'roxxsolver.com': 'dofus3',
    'www.roxxsolver.com': 'dofus3',
}

# They answer 403 without a Referer on their own host
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36')

TIMEOUT = 20

MAX_BODY = 2 * 1024 * 1024

# Floor, not a version check: low level items share ids across versions
MIN_RESOLVED = 0.6

_ID = re.compile(r'/(\d{3,})')


class ImportError_(Exception):
    """Stops an import; reason is a key the caller translates."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class BodyTooLarge(Exception):
    """The answer is longer than MAX_BODY."""


class _RedirectOnAllowlist(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to https on one of the given hosts."""

    def __init__(self, hosts):
        super().__init__()
        self.hosts = frozenset(hosts)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        cible = urllib.parse.urlsplit(newurl)
        if (cible.scheme != 'https' or cible.port not in (None, 443)
                or (cible.hostname or '') not in self.hosts):
            raise urllib.error.HTTPError(
                newurl, code, 'redirect refused', headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _urlopen_allowlisted(requete, timeout=None, hosts=()):
    ouvreur = urllib.request.build_opener(_RedirectOnAllowlist(hosts))
    return ouvreur.open(requete, timeout=timeout)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect comes back as the HTTPError of its 30x, Location in its headers."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _urlopen_no_redirect(requete, timeout=None):
    return urllib.request.build_opener(_NoRedirect()).open(requete, timeout=timeout)


def _open_allowlisted(requete, hosts, opener=None, timeout=TIMEOUT):
    """The answer's bytes; redirects stay on https and on hosts, BodyTooLarge past MAX_BODY."""
    ouvreur = opener or functools.partial(_urlopen_allowlisted, hosts=hosts)
    with ouvreur(requete, timeout=timeout) as reponse:
        corps = reponse.read(MAX_BODY + 1)
    if len(corps) > MAX_BODY:
        raise BodyTooLarge()
    return corps


# At the start only: a stuffer link's base64 can contain '//'
_SCHEME = re.compile(r'^[a-z][a-z0-9+.-]*://', re.I)

MAX_POINTS = 9999


def _host_and_path(url):
    url = (url or '').strip()
    if not url:
        return None, ''
    if not _SCHEME.match(url):
        url = 'https://' + url
    reste = url.split('//', 1)[1]
    # Host ends at the first '/', '?' or '#': "site.net?stuff=..." has no path
    fin = min([at for at in (reste.find(sep) for sep in '/?#') if at != -1]
              or [len(reste)])
    host, chemin = reste[:fin], reste[fin:]
    if not chemin.startswith('/'):
        chemin = '/' + chemin
    return host.split(':')[0].lower(), chemin


def parse_link(url):
    """(host, build id) for a DofusBook link, or None."""
    host, chemin = _host_and_path(url)
    if host not in HOSTS:
        return None
    # Path only: the query can hold digits, a stuffer link's base64 among them
    trouve = _ID.search(chemin.partition('?')[0].partition('#')[0])
    if not trouve:
        return None
    return host, trouve.group(1)


def is_short_link(url):
    host, _chemin = _host_and_path(url)
    return host in SHORT_HOSTS


def resolve_short_link(url, opener=None):
    """The full link a short link redirects to, kept only on HOSTS over https; raises ImportError_."""
    host, chemin = _host_and_path(url)
    if host not in SHORT_HOSTS:
        raise ImportError_('short_link')
    requete = urllib.request.Request(
        'https://%s%s' % (host, chemin.partition('#')[0]), headers={
            'User-Agent': USER_AGENT,
            'Referer': 'https://%s/' % host,
            'Accept': 'text/html',
        })
    ouvreur = opener or _urlopen_no_redirect
    try:
        with ouvreur(requete, timeout=TIMEOUT) as reponse:
            code = getattr(reponse, 'status', None) or reponse.getcode()
            location = reponse.headers.get('Location')
    except urllib.error.HTTPError as erreur:
        code, location = erreur.code, (erreur.headers or {}).get('Location')
        erreur.close()
        if code == 404:
            raise ImportError_('not_found')
    except Exception:
        raise ImportError_('unreachable')
    if code not in _REDIRECT_CODES or not location or len(location) > MAX_LOCATION:
        raise ImportError_('short_link')
    cible = urllib.parse.urljoin(requete.full_url, location.strip())
    try:
        parties = urllib.parse.urlsplit(cible)
        port = parties.port
    except ValueError:
        raise ImportError_('short_link')
    if (parties.scheme != 'https' or port not in (None, 443)
            or (parties.hostname or '') not in HOSTS):
        raise ImportError_('short_link')
    return cible


def parse_stuffer_link(url):
    """(host, stuff parameter) for a stuffer link, or None."""
    import urllib.parse
    host, chemin = _host_and_path(url)
    if host not in HOSTS and host not in STUFFER_HOSTS:
        return None
    requete = chemin.partition('?')[2].partition('#')[0]
    valeurs = urllib.parse.parse_qs(requete).get('stuff')
    if not valeurs or not valeurs[0].strip():
        return None
    return host, valeurs[0]


def is_stuffer_path(url):
    """Whether the link points at their stuffer page, even with a damaged parameter."""
    from chardata import roxx_norm
    host, chemin = _host_and_path(url)
    chemin = chemin.partition('?')[0].partition('#')[0]
    return host in HOSTS and any(
        '/%s/' % page in chemin
        for page in ('dofus-stuffer', roxx_norm.DOFUSBOOK_MODE) + roxx_norm.OTHER_DOFUSBOOK_MODES)


def parse_norm_link(url):
    """(host, token) for a link whose token is in the RoxxSolver norm, or None."""
    from chardata import dofusbook_export, roxx_norm
    host, chemin = _host_and_path(url)
    game_version = HOSTS.get(host) or ROXX_HOSTS.get(host)
    if game_version is None or not dofusbook_export.uses_norm(game_version):
        return None
    requete = chemin.partition('?')[2].partition('#')[0]
    valeurs = urllib.parse.parse_qs(requete).get(
        'build' if host in ROXX_HOSTS else 'stuff')
    jeton = valeurs[0].strip() if valeurs else ''
    if not roxx_norm.is_token(jeton):
        return None
    return host, jeton


def fetch_build(host, build_id, opener=None):
    """Their payload for one public build."""
    # Their API ignores the segment between stuffs and public
    url = 'https://%s/api/stuffs/x/public/%s' % (host, build_id)
    requete = urllib.request.Request(url, headers={
        'User-Agent': USER_AGENT,
        'Referer': 'https://%s/' % host,
        'Accept': 'application/json',
    })
    try:
        charge = json.loads(_open_allowlisted(requete, HOSTS, opener))
    except urllib.error.HTTPError as erreur:
        raise ImportError_('not_found' if erreur.code == 404 else 'refused')
    except BodyTooLarge:
        raise ImportError_('unreadable')
    except Exception:
        raise ImportError_('unreachable')
    if not isinstance(charge, dict) or 'items' not in charge:
        raise ImportError_('unreadable')
    return charge


def _payload_items(payload, game_version):
    from chardata import roxx_norm
    from fashionistapulp.structure import get_structure
    structure = get_structure(game_version)
    slots = (payload.get('stuff') or {}).get('stuffItem')
    types = {str(ident): roxx_norm.TYPE_BY_SLOT[slot] for slot, ident in slots.items()
             if ident is not None and slot in roxx_norm.TYPE_BY_SLOT} if isinstance(slots, dict) else {}
    for entry in payload.get('items') or []:
        yield entry, roxx_norm.item_in_slot(structure, entry.get('official'), types.get(str(entry.get('id'))))


def unplaced_ankama_ids(payload, game_version):
    """The Ankama ids behind map_items' names we could not place, in the same order."""
    return [entry.get('official') for entry, item in _payload_items(payload, game_version)
            if item is None]


def map_items(payload, game_version):
    """([our item ids], [names we could not place])."""
    trouves = []
    manquants = []
    for entree, item in _payload_items(payload, game_version):
        if item is None:
            manquants.append(entree.get('name') or str(entree.get('official')))
        else:
            trouves.append(item.id)
    return trouves, manquants


# Their base stat codes, in our STATS_NAMES order (base_vi, scroll_vi...)
THEIR_BASE_KEYS = ('vi', 'sa', 'fo', 'in', 'ch', 'ag')


def base_stats(stuff):
    """({our stat: points spent}, {our stat: scrolled}) from stuff.stuffCarac."""
    from fashionistapulp.dofus_constants import STATS_NAMES
    carac = stuff.get('stuffCarac') or {}
    if not isinstance(carac, dict):
        return {}, {}
    points, parchos = {}, {}
    for (nom, _cle), leur in zip(STATS_NAMES, THEIR_BASE_KEYS):
        base = carac.get('base_' + leur)
        parcho = carac.get('scroll_' + leur)
        if isinstance(base, int) and not isinstance(base, bool) and base > 0:
            points[nom] = base
        if isinstance(parcho, int) and not isinstance(parcho, bool) and parcho > 0:
            parchos[nom] = parcho
    return points, parchos


# Their stat codes to our keys; a missing code has no key on our side
FM_CODES = {
    'vi': 'vit', 'sa': 'wis', 'fo': 'str', 'in': 'int', 'ch': 'cha', 'ag': 'agi',
    'pa': 'ap', 'pm': 'mp', 'po': 'range', 'ic': 'summon', 'pp': 'pp',
    'ii': 'init', 'so': 'heals', 'pd': 'pod', 'cc': 'ch', 'ec': 'cf',
    'ta': 'lock', 'fu': 'dodge', 'epa': 'apres', 'epm': 'mpres',
    'rpa': 'apred', 'rpm': 'mpred', 'rv': 'ref', 'pu': 'pow', 'dmg': 'dam',
    'dnf': 'neutdam', 'dtf': 'earthdam', 'dff': 'firedam', 'def': 'waterdam',
    'daf': 'airdam', 'dc': 'cridam', 'dp': 'pshdam', 'pi': 'trapdam',
    'pip': 'trapdamper', 'dm': 'permedam', 'dd': 'perrandam',
    'dw': 'perweadam', 'ds': 'perspedam',
    'rn': 'neutres', 'rt': 'earthres', 'rf': 'fireres', 're': 'waterres',
    'ra': 'airres', 'rnp': 'neutresper', 'rtp': 'earthresper',
    'rfp': 'fireresper', 'rep': 'waterresper', 'rap': 'airresper',
    'rc': 'crires', 'rp': 'pshres', 'rm': 'respermee', 'rd': 'resperran',
    'rw': 'resperwea',
}

WEAPON_FIELDS = (
    ('damage', 'fmWeapon', 'fm_weapon', 'd'),
    ('steal', 'fmStealWeapon', 'fm_steal_weapon', 'v'),
    ('heal', 'fmHealWeapon', 'fm_heal_weapon', 'pv'),
)

_WEAPON_CODE = re.compile(r'([a-z]+)-([0-9]{1,3})')


def weapon_letters():
    from fashionistapulp import weapon_forge
    letters = {}
    for code, key in FM_CODES.items():
        if (len(code) == 3 and code[0] == 'd' and code[2] == 'f'
                and key[:-len('dam')] in weapon_forge.ELEMENTS):
            letters[code[1]] = key[:-len('dam')]
    return letters


def read_weapon_code(game_version, kind, code):
    from fashionistapulp import weapon_forge
    prefix = dict((k, p) for k, _field, _key, p in WEAPON_FIELDS)[kind]
    found = _WEAPON_CODE.fullmatch(code) if isinstance(code, str) else None
    if found is None or not found.group(1).startswith(prefix):
        return None
    element = weapon_letters().get(found.group(1)[len(prefix):])
    rate = int(found.group(2))
    for offered_element, tier in weapon_forge.offer(game_version, kind):
        if (offered_element == element
                and weapon_forge.percent(game_version, kind, tier) == rate):
            return element, tier
    return None


def read_weapon_forge(build, game_version):
    choice, unread = {}, []
    for kind, _field, key, _prefix in WEAPON_FIELDS:
        code = build.get(key)
        if not code:
            continue
        entry = read_weapon_code(game_version, kind, code)
        if entry is None:
            unread.append(code)
        else:
            choice[kind] = entry
    return choice, unread


def _slot_items(payload, game_version):
    """[(their slot code, item, {stat code: value})] for the pieces whose fmItems hold lines."""
    from chardata import roxx_norm
    from fashionistapulp.structure import get_structure
    structure = get_structure(game_version)
    stuff = payload.get('stuff') or {}
    par_emplacement = stuff.get('stuffItem') or {}
    fm = payload.get('fmItems') or {}
    if not isinstance(fm, dict) or not isinstance(par_emplacement, dict):
        return []
    officiel_par_leur_id = {}
    for entree in payload.get('items') or []:
        try:
            officiel_par_leur_id[str(entree.get('id'))] = int(entree.get('official'))
        except (TypeError, ValueError):
            continue
    trouves = []
    for slot, lignes in fm.items():
        if not isinstance(lignes, dict) or not lignes:
            continue
        leur_id = par_emplacement.get(slot)
        ankama = officiel_par_leur_id.get(str(leur_id)) if leur_id is not None else None
        item = roxx_norm.item_in_slot(structure, ankama, roxx_norm.TYPE_BY_SLOT.get(slot))
        if item is not None:
            trouves.append((slot, item, lignes))
    return trouves


def rune_variant_of_lines(item, lines, structure, runes):
    """(variant key, None) when the sheet's lines, laid over the item's own, equal one rune variant and not the base, (None, True) when two variants fit, else (None, None)."""
    from fashionistapulp import dracorune_terms
    if not dracorune_terms.is_eligible(item, structure, runes):
        return None, None
    base = {}
    for stat_id, value in item.stats:
        base[stat_id] = base.get(stat_id, 0) + value
    shown = dict(base)
    for code, value in lines.items():
        if not isinstance(value, int) or isinstance(value, bool):
            return None, None
        stat = structure.get_stat_by_key(FM_CODES.get(code) or '')
        if stat is None:
            return None, None
        shown[stat.id] = value
    shown = {stat_id: value for stat_id, value in shown.items() if value}
    if shown == {stat_id: value for stat_id, value in base.items() if value}:
        return None, None
    found = []
    for variant in dracorune_terms.item_variants(item, runes, structure):
        lines_of = dict(base)
        for stat_id, change in variant.delta:
            lines_of[stat_id] = lines_of.get(stat_id, 0) + change
        if {stat_id: value for stat_id, value in lines_of.items() if value} == shown:
            found.append(variant.key)
    if len(found) == 1:
        return found[0], None
    return None, bool(found) or None


def read_dracorunes(payload, game_version):
    """({their slot code: (item id, variant key)}, [item ids whose rune is ambiguous], [their slot codes]): empty on a version without a runes file."""
    from fashionistapulp.model import readable_runes
    from fashionistapulp.structure import get_structure
    runes = readable_runes(game_version)
    read, unread, unread_slots = {}, [], []
    if runes is None:
        return read, unread, unread_slots
    structure = get_structure(game_version)
    for slot, item, lignes in _slot_items(payload, game_version):
        try:
            key, ambiguous = rune_variant_of_lines(item, lignes, structure, runes)
        except (KeyError, TypeError, ValueError):
            continue
        if key is not None:
            read[slot] = (item.id, key)
        elif ambiguous:
            unread.append(item.id)
            unread_slots.append(slot)
    return read, unread, unread_slots


def item_rolls(payload, game_version, skip_slots=(), only_slots=None):
    """({item id: [{'key', 'value'}]}, [(item id, code, value) we have no key for])."""
    from fashionistapulp.structure import get_structure
    structure = get_structure(game_version)
    # fmItems: {their slot code: {stat code: final value of the line}}
    rolls, sans_cle = {}, []
    for slot, item, lignes in _slot_items(payload, game_version):
        if slot in skip_slots or (only_slots is not None and slot not in only_slots):
            continue
        for code, valeur in lignes.items():
            if not isinstance(valeur, int) or isinstance(valeur, bool):
                continue
            cle = FM_CODES.get(code)
            if cle is None or structure.get_stat_by_key(cle) is None:
                sans_cle.append((item.id, code, valeur))
                continue
            rolls.setdefault(item.id, []).append({'key': cle, 'value': valeur})
    return rolls, sans_cle


def read_class(stuff, game_version):
    """Our class key from their allowed_classes, Ankama breed ids; None for no class, several, or one this game lacks."""
    from chardata.character_look import CLASS_TO_BREED
    from chardata.version_compat import class_exists_in_version
    classes = stuff.get('allowed_classes')
    if not isinstance(classes, list) or len(classes) != 1 or isinstance(classes[0], bool):
        return None
    char_class = next((nom for nom, breed in CLASS_TO_BREED.items()
                       if breed == classes[0]), None)
    if char_class is None or not class_exists_in_version(char_class, game_version):
        return None
    return char_class


def is_exo(item, stat, value):
    """True when a line's final value passes the top of the piece's own line."""
    from chardata import roxx_norm
    catalogue = roxx_norm.catalogue_rolls(item)
    ranges = getattr(item, 'stat_ranges', None) or {}
    return value > ranges.get(stat.id, (0, catalogue.get(stat.id, 0)))[1]


def read_exos(rolls, fm_global, game_version):
    """({exo option: flag, or piece count where each piece takes its own exo}, build-wide lines that are not an exo)."""
    from fashionistapulp.exo_options import EXO_OPTIONS, exo_count, exo_per_item
    from fashionistapulp.structure import get_structure
    structure = get_structure(game_version)
    par_piece = exo_per_item(game_version)
    option_par_cle = dict(EXO_OPTIONS)
    exos = {}

    def ajoute(option, nombre):
        exos[option] = exo_count(exos.get(option)) + nombre if par_piece else True

    # On Retro the option adds to the exos already saved as rolls
    if not par_piece:
        for item_id, lignes in rolls.items():
            item = structure.get_item_by_id(item_id)
            for ligne in lignes:
                option = option_par_cle.get(ligne['key'])
                stat = structure.get_stat_by_key(ligne['key'])
                if option and item is not None and is_exo(item, stat, ligne['value']):
                    ajoute(option, 1)
    globale = {}
    for code, valeur in fm_global.items():
        option = option_par_cle.get(FM_CODES.get(code))
        if (option and isinstance(valeur, int) and not isinstance(valeur, bool)
                and valeur > 0):
            ajoute(option, valeur)
        else:
            globale[code] = valeur
    return ({option: exos.get(option, 0 if par_piece else False)
             for _cle, option in EXO_OPTIONS}, globale)


def read_build(url, opener=None):
    """Everything the caller needs to offer the player a build, or raise."""
    if is_short_link(url):
        cible = resolve_short_link(url, opener=opener)
        try:
            return read_build(cible, opener=opener)
        except ImportError_ as erreur:
            if erreur.reason == 'not_a_link':
                raise ImportError_('short_link')
            raise
    norm = parse_norm_link(url)
    if norm is not None:
        return read_norm_link(*norm)
    if _host_and_path(url)[0] in ROXX_HOSTS:
        raise ImportError_('bad_link')
    stuffer = parse_stuffer_link(url)
    if stuffer is not None:
        return read_stuffer_link(*stuffer)
    if is_stuffer_path(url):
        # Stuffer link with its parameter lost in the copy
        raise ImportError_('bad_link')
    analyse = parse_link(url)
    if analyse is None:
        raise ImportError_('not_a_link')
    host, build_id = analyse
    game_version = HOSTS[host]
    payload = fetch_build(host, build_id, opener=opener)

    items, manquants = map_items(payload, game_version)
    total = len(items) + len(manquants)
    if not total:
        # An unsupported x-lang answers 200 with an empty item list
        raise ImportError_('empty')
    if len(items) / float(total) < MIN_RESOLVED:
        raise ImportError_('wrong_version')

    stuff = payload.get('stuff') or {}
    niveau = stuff.get('character_level')
    points, parchos = base_stats(stuff)
    runes_lues, runes_ambigues, slots_ambigus = read_dracorunes(payload, game_version)
    rolls, sans_cle = item_rolls(payload, game_version,
                                 skip_slots=set(runes_lues) | set(slots_ambigus))
    globale = payload.get('fmGlobal')
    exos, globale = read_exos(rolls, globale if isinstance(globale, dict) else {},
                              game_version)
    char_class = read_class(stuff, game_version)
    lu = {
        'game_version': game_version,
        'source_host': host,
        'build_id': build_id,
        'name': (stuff.get('name') or '').strip()[:50],
        'level': niveau if isinstance(niveau, int) and 1 <= niveau <= 200 else None,
        'item_ids': items,
        'missing': manquants,
        'missing_ankama_ids': unplaced_ankama_ids(payload, game_version),
        'base_points': points,
        'base_scrolled': parchos,
        'rolls': rolls,
        'fm_unmapped': sans_cle,
        # Build-wide lines and the weapon element string: no piece holds them
        'fm_global': globale,
        'fm_weapon': payload.get('fmWeapon') or None,
        'fm_steal_weapon': payload.get('fmStealWeapon') or None,
        'fm_heal_weapon': payload.get('fmHealWeapon') or None,
        'exo_options': exos,
        'class_is_unknown': char_class is None,
    }
    if char_class is not None:
        lu['char_class'] = char_class
    genre = stuff.get('character_gender')
    if genre in (0, 1) and not isinstance(genre, bool):
        lu['gender'] = genre
    if runes_lues:
        lu['dracorunes'] = [runes_lues[slot] for slot in sorted(runes_lues)]
        lu['dracorune_rolls'] = item_rolls(payload, game_version, only_slots=runes_lues)[0]
    if runes_ambigues:
        lu['dracorunes_unread'] = runes_ambigues
    return lu


def read_stuffer_link(host, stuff):
    """Same shape as `read_build`, from a link that carries the whole build."""
    from chardata import dofusbook_export, roxx_norm
    from fashionistapulp.dofus_constants import STATS_NAMES
    from fashionistapulp.exo_options import exo_per_item
    from fashionistapulp.structure import get_structure
    game_version = HOSTS.get(host) or STUFFER_HOSTS[host]
    try:
        lu = dofusbook_export.read_payload(stuff)
    except ValueError:
        raise ImportError_('bad_link')
    if not all(0 <= points <= MAX_POINTS for points in lu['points']):
        raise ImportError_('bad_link')

    structure = get_structure(game_version)
    items, manquants, inconnus = [], [], []
    for (slot, codes), groupe in zip(dofusbook_export.GROUPS, lu['ids']):
        for ankama in groupe[:len(codes)]:
            item = roxx_norm.item_in_slot(structure, ankama, slot)
            if item is None:
                manquants.append(str(ankama))
                inconnus.append(ankama)
            else:
                items.append(item.id)
    total = len(items) + len(manquants)
    if not total:
        raise ImportError_('empty')
    if len(items) / float(total) < MIN_RESOLVED:
        raise ImportError_('wrong_version')

    points, parchos = {}, {}
    for (nom, _cle), depense, parcho in zip(STATS_NAMES, lu['points'],
                                            lu['scrolls']):
        if depense > 0:
            points[nom] = depense
        if parcho > 0:
            parchos[nom] = parcho
    niveau = lu['level']
    # All three, off included: a new level 200 build starts with AP and MP exo on
    exos = {option: bool(lu['exos'] & bit) for option, bit in (
        ('ap_exo', dofusbook_export.EXO_AP), ('mp_exo', dofusbook_export.EXO_MP),
        ('range_exo', dofusbook_export.EXO_RANGE))}
    if exo_per_item(game_version):
        exos = {option: int(flag) for option, flag in exos.items()}
    # Their forgemagie is one total per stat for the whole build
    forge = {dofusbook_export.VE[index]: valeur for index, valeur
             in dofusbook_export.global_forge(lu).items()}
    return {
        'game_version': game_version,
        'source_host': host,
        'build_id': None,
        'name': '',
        'level': niveau if 1 <= niveau <= 200 else None,
        'item_ids': items,
        'missing': manquants,
        'missing_ankama_ids': inconnus,
        'base_points': points,
        'base_scrolled': parchos,
        'rolls': {},
        'fm_unmapped': [],
        'fm_global': forge,
        'fm_weapon': None,
        'exo_options': exos,
        # Every scroll is stated, zeros included
        'base_stats_complete': True,
        'class_is_unknown': True,
    }


def _norm_items(norm, structure):
    """([(norm slot, item)], [missing ankama ids as text], [missing ankama ids])."""
    from chardata import roxx_norm
    trouves, manquants, inconnus = [], [], []
    for slot, ankama in enumerate(norm['ids']):
        if not ankama:
            continue
        item = roxx_norm.item_in_slot(structure, ankama, roxx_norm.SLOT_TYPES[slot])
        if item is None:
            manquants.append(str(ankama))
            inconnus.append(ankama)
        else:
            trouves.append((slot, item))
    return trouves, manquants, inconnus


def _norm_code(index):
    from chardata import roxx_norm
    return roxx_norm.STATS[index] if index < len(roxx_norm.STATS) else str(index)


def _norm_rolls(norm, trouves, structure):
    from chardata import roxx_norm
    from chardata.fashionista_build import _gelanos
    from fashionistapulp.exo_options import EXO_OPTIONS
    gelanos = _gelanos(structure)
    item_ids, different, first = [], [], {}
    rolls, sans_cle, exos = {}, [], {}
    option_par_cle = dict(EXO_OPTIONS)
    for slot, item in trouves:
        valeurs = {}
        defaut = roxx_norm.default_rolls(item)
        catalogue = roxx_norm.catalogue_rolls(item)
        for index, changement in norm['pieces'][slot]:
            cle = roxx_norm.stat_key(index)
            stat = structure.get_stat_by_key(cle) if cle else None
            if stat is None:
                sans_cle.append((item.id, _norm_code(index), changement))
                continue
            valeur = defaut.get(stat.id, 0) + changement
            if valeur == catalogue.get(stat.id, 0):
                continue
            valeurs[cle] = valeur
        if gelanos and item is gelanos[1] and valeurs == {'mp': 1}:
            item = gelanos[0]
            valeurs = {}
        item_ids.append(item.id)
        if item.id in first:
            if valeurs != first[item.id]:
                different.append(len(item_ids) - 1)
            continue
        first[item.id] = valeurs
        for cle, valeur in valeurs.items():
            rolls.setdefault(item.id, []).append({'key': cle, 'value': valeur})
            if cle in option_par_cle and is_exo(item, structure.get_stat_by_key(cle), valeur):
                exos[option_par_cle[cle]] = True
    if gelanos and gelanos[0].id in item_ids:
        exos.setdefault('mp_exo', 'gelano')
    return item_ids, rolls, different, sans_cle, exos


def _norm_weapon_codes(norm, trouves, structure):
    """{build key: weapon code} for the element the token puts on the weapon."""
    from chardata import roxx_norm
    from fashionistapulp import weapon_forge
    if not 1 <= norm['element'] <= roxx_norm.ELEMENT_COUNT:
        return {}
    arme = next((item for slot, item in trouves if slot == 0), None)
    weapon = structure.get_weapon_for_item(arme) if arme is not None else None
    convertible = getattr(weapon, 'convertible', None) or {}
    lettre = {element: letter for letter, element in weapon_letters().items()}[
        weapon_forge.ELEMENTS[norm['element'] - 1]]
    taux = roxx_norm.POTION_PERCENT[norm['potion']]
    return {key: '%s%s-%d' % (prefix, lettre, taux)
            for kind, _field, key, prefix in WEAPON_FIELDS if convertible.get(kind)}


def read_norm_link(host, token):
    """Same shape as `read_build`, from a token in the RoxxSolver norm; never fetches."""
    from chardata import roxx_norm
    from chardata.version_compat import class_exists_in_version
    from fashionistapulp.dofus_constants import STATS_NAMES, get_soft_caps_for
    from fashionistapulp.exo_options import EXO_OPTIONS, exo_count, exo_per_item
    from fashionistapulp.structure import get_structure
    game_version = HOSTS.get(host) or ROXX_HOSTS[host]
    try:
        norm = roxx_norm.decode(token)
    except ValueError:
        raise ImportError_('bad_link')

    structure = get_structure(game_version)
    trouves, manquants, inconnus = _norm_items(norm, structure)
    total = len(trouves) + len(manquants)
    if not total:
        raise ImportError_('empty')
    if len(trouves) / float(total) < MIN_RESOLVED:
        raise ImportError_('wrong_version')

    char_class = roxx_norm.class_name(norm['class'])
    if char_class is not None and not class_exists_in_version(char_class, game_version):
        char_class = None
    caps = get_soft_caps_for(game_version, char_class)
    noms = {cle: nom for nom, cle in STATS_NAMES}
    points, parchos = {}, {}
    for cle, capital, parcho in zip(roxx_norm.characteristic_keys(),
                                    norm['capital'], norm['scrolls']):
        base = roxx_norm.base_for(capital, caps[cle])
        if base > 0:
            points[noms[cle]] = min(base, MAX_POINTS)
        if parcho > 0:
            parchos[noms[cle]] = parcho

    item_ids, rolls, different, sans_cle, exos = _norm_rolls(norm, trouves, structure)
    option_par_cle = dict(EXO_OPTIONS)
    globale = {}
    for index, valeur in norm['global']:
        option = option_par_cle.get(roxx_norm.stat_key(index))
        if option is not None and valeur > 0:
            exos[option] = (exo_count(exos.get(option)) + valeur
                            if exo_per_item(game_version) else True)
        else:
            globale[_norm_code(index)] = valeur
    suffixe = roxx_norm.NAME_SUFFIX.strip()
    nom = norm['name'].strip()
    if nom == roxx_norm.SITE_NAME:
        nom = ''
    elif nom.endswith(suffixe):
        nom = nom[:-len(suffixe)].strip()
    lu = {
        'game_version': game_version,
        'source_host': host,
        'build_id': None,
        'name': nom[:50],
        'level': norm['level'] if 1 <= norm['level'] <= roxx_norm.MAX_LEVEL else None,
        'gender': norm['gender'],
        'item_ids': item_ids,
        'different_rolls': different,
        'missing': manquants,
        'missing_ankama_ids': inconnus,
        'base_points': points,
        'base_scrolled': parchos,
        'rolls': rolls,
        'fm_unmapped': sans_cle,
        'fm_global': globale,
        'fm_weapon': None,
        # Off included: a new level 200 build starts with AP and MP exo on
        'exo_options': {option: exos.get(option, False) for _cle, option in EXO_OPTIONS},
        'base_stats_complete': True,
        'class_is_unknown': char_class is None,
    }
    if char_class is not None:
        lu['char_class'] = char_class
    lu.update(_norm_weapon_codes(norm, trouves, structure))
    return lu
