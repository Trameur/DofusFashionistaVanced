# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Read a public DofusCreator project from its link; Retro is not read, and a smithmagic line over one the piece has is reported, not applied."""

import json
import re
import urllib.error
import urllib.request

from chardata.dofusbook_import import (
    BodyTooLarge, ImportError_, USER_AGENT, TIMEOUT, _open_allowlisted, read_exos)

# Their host to our game version; the Retro subdomain is left out on purpose
HOSTS = {
    'dofuscreator.com': 'dofus3',
    'www.dofuscreator.com': 'dofus3',
}

# Their site serves one project under the word of each language
_CODE = re.compile(r'^/(?:projet|project|projeto|proyecto)/([A-Za-z0-9]{3,12})/?$')

# Their class names (raca) to ours, read off their class selector
CLASSES = {
    'cra': 'Cra', 'ecaflip': 'Ecaflip', 'eliotrope': 'Eliotrope',
    'eniripsa': 'Eniripsa', 'enutrof': 'Enutrof', 'feca': 'Feca',
    'huppermago': 'Huppermage', 'iop': 'Iop', 'kilorf': 'Ouginak',
    'lancedur': 'Forgelance', 'osamodas': 'Osamodas', 'pandawa': 'Pandawa',
    'roublard': 'Rogue', 'sacrier': 'Sacrier', 'sadida': 'Sadida',
    'sram': 'Sram', 'steamer': 'Foggernaut', 'xelor': 'Xelor',
    'zobal': 'Masqueraider',
}

# Their six characteristics to ours, same order as BASE_STATS
STATS = (
    ('vitalidade', 'Vitality'), ('sabedoria', 'Wisdom'), ('forca', 'Strength'),
    ('inteligencia', 'Intelligence'), ('sorte', 'Chance'),
    ('agilidade', 'Agility'),
)


# The names of their smithmagic menu to our stat keys
EXO_KEYS = {
    'vitalidade': 'vit', 'sabedoria': 'wis', 'forca': 'str', 'inteligencia': 'int',
    'sorte': 'cha', 'agilidade': 'agi', 'pa': 'ap', 'pm': 'mp', 'alcance': 'range',
    'potencia': 'pow', 'critico': 'ch', 'iniciativa': 'init', 'invocacoes': 'summon',
    'prospeccao': 'pp', 'cura': 'heals', 'retirada_pa': 'apred', 'retirada_pm': 'mpred',
    'esquiva_pa': 'apres', 'esquiva_pm': 'mpres', 'bloqueio': 'lock', 'fuga': 'dodge',
    'danos': 'dam', 'danos_terra': 'earthdam', 'danos_fogo': 'firedam', 'danos_ar': 'airdam',
    'danos_agua': 'waterdam', 'danos_neutro': 'neutdam', 'danos_empurrao': 'pshdam',
    'danos_criticos': 'cridam', 'danos_feiticos': 'perspedam', 'danos_distancia': 'perrandam',
    'danos_corpo': 'permedam', 'danos_armas': 'perweadam',
    'resistencia_danos_terra': 'earthres', 'resistencia_danos_fogo': 'fireres',
    'resistencia_danos_ar': 'airres', 'resistencia_danos_agua': 'waterres',
    'resistencia_danos_neutra': 'neutres', 'resistencia_terra': 'earthresper',
    'resistencia_fogo': 'fireresper', 'resistencia_ar': 'airresper',
    'resistencia_agua': 'waterresper', 'resistencia_neutra': 'neutresper',
    'resistencia_empurrao': 'pshres', 'resistencia_critica': 'crires',
    'resistencia_distancia': 'resperran', 'resistencia_corpo': 'respermee',
}


def _host_and_path(url):
    url = (url or '').strip()
    if not url:
        return None, ''
    if '//' not in url:
        url = 'https://' + url
    reste = url.split('//', 1)[1]
    host, _, chemin = reste.partition('/')
    return host.split(':')[0].lower(), '/' + chemin.split('?', 1)[0].split('#', 1)[0]


def parse_link(url):
    """(host, project code) for a link on a host we read, or None."""
    host, chemin = _host_and_path(url)
    if host not in HOSTS:
        return None
    trouve = _CODE.match(chemin)
    if not trouve:
        return None
    return host, trouve.group(1)


def fetch_project(host, code, opener=None):
    """The page of one project, as text. GET, no body, two headers."""
    url = 'https://%s/projet/%s' % (host, code)
    requete = urllib.request.Request(url, headers={
        'User-Agent': USER_AGENT,
        'Accept': 'text/html',
    })
    try:
        octets = _open_allowlisted(requete, HOSTS, opener, TIMEOUT)
    except urllib.error.HTTPError as erreur:
        raise ImportError_('not_found' if erreur.code == 404 else 'refused')
    except BodyTooLarge:
        raise ImportError_('unreadable')
    except Exception:
        raise ImportError_('unreachable')
    try:
        return octets.decode('utf-8', 'replace')
    except Exception:
        raise ImportError_('unreadable')


_QUOTED = re.compile(r'"(?:[^"\\\n]|\\.)*"')


def _outside_quotes(texte):
    """The script with its quoted strings blanked, each character still at its place."""
    return _QUOTED.sub(lambda chaine: ' ' * len(chaine.group()), texte)


def _bloc(texte, cle):
    """The JSON object literal after <cle>: in the inline script, by brace counting"""
    debut = _outside_quotes(texte).find(cle + ':')
    if debut == -1:
        return None
    ouvre = texte.find('{', debut)
    if ouvre == -1:
        return None
    profondeur = 0
    for i in range(ouvre, len(texte)):
        if texte[i] == '{':
            profondeur += 1
        elif texte[i] == '}':
            profondeur -= 1
            if profondeur == 0:
                try:
                    return json.loads(texte[ouvre:i + 1])
                except ValueError:
                    return None
    return None


def parse_project(html):
    """{name, level, race, items, points, scrolls} from the page, or raise; items is [(slot, ankama id, exos)] in page order"""
    debut = html.find('var projeto')
    if debut == -1:
        raise ImportError_('not_found')
    fin = html.find('</script>', debut)
    script = html[debut:fin if fin != -1 else None]
    itens = _bloc(script, 'itens')
    if not isinstance(itens, dict):
        raise ImportError_('unreadable')
    pieces = []
    for slot, valeur in itens.items():
        if not isinstance(valeur, dict):
            continue
        try:
            ankama = int(valeur.get('id'))
        except (TypeError, ValueError):
            continue
        exos = valeur.get('exos') or []
        pieces.append((slot, ankama, exos if isinstance(exos, list) else []))
    niveau = re.search(r'level:\s*(\d{1,3})', _outside_quotes(script))
    nom = re.search(r'nome:\s*"([^"\n]*)"', script)
    race = re.search(r'raca:\s*"([a-z]+)"', script)
    return {
        'name': (nom.group(1).strip() if nom else '')[:50],
        'level': int(niveau.group(1)) if niveau else None,
        'race': race.group(1) if race else '',
        'items': pieces,
        'points': _bloc(script, 'distribuidos') or {},
        'scrolls': _bloc(script, 'pergaminhos') or {},
    }


def _added_lines(item, exos, structure):
    """([{'key', 'value'}] the piece does not have, True when an exo is left out)."""
    added, left_out = {}, False
    own = dict(structure.get_item_by_id(item.id).stats or ())
    for exo in exos:
        code, value = exo if isinstance(exo, list) and len(exo) == 2 else (None, None)
        stat = structure.get_stat_by_key(EXO_KEYS.get(code)) if isinstance(code, str) else None
        if (stat is None or stat.id in own or not isinstance(value, int)
                or isinstance(value, bool) or value <= 0):
            left_out = True
            continue
        added[stat.key] = added.get(stat.key, 0) + value
    return [{'key': key, 'value': value} for key, value in added.items()], left_out


def _stats(leurs, lowest=1):
    notres = {}
    for leur, notre in STATS:
        valeur = leurs.get(leur) if isinstance(leurs, dict) else None
        if isinstance(valeur, int) and not isinstance(valeur, bool) and valeur >= lowest:
            notres[notre] = valeur
    return notres


def read_build(url, opener=None):
    """The same shape as dofusbook_import.read_build, plus char_class and fm_not_carried"""
    from fashionistapulp.structure import get_structure
    analyse = parse_link(url)
    if analyse is None:
        raise ImportError_('not_a_link')
    host, code = analyse
    game_version = HOSTS[host]
    projet = parse_project(fetch_project(host, code, opener=opener))
    structure = get_structure(game_version)
    item_ids, manquants, inconnus, avec_fm, rolls = [], [], [], [], {}
    for slot, ankama, exos in projet['items']:
        item = structure.items_dict_ankama.get(ankama)
        if item is None:
            manquants.append('#%d (%s)' % (ankama, slot))
            inconnus.append(ankama)
            continue
        item_ids.append(item.id)
        added, left_out = _added_lines(item, exos, structure)
        if added:
            rolls[item.id] = added
        if left_out:
            avec_fm.append(item.id)
    if not item_ids and not manquants:
        raise ImportError_('empty')
    exos_du_build, _rest = read_exos(rolls, {}, game_version)
    niveau = projet['level']
    return {
        'game_version': game_version,
        'source_host': host,
        'build_id': code,
        'name': projet['name'],
        'level': niveau if isinstance(niveau, int) and 1 <= niveau <= 200 else None,
        'item_ids': item_ids,
        'missing': manquants,
        'missing_ankama_ids': inconnus,
        'base_points': _stats(projet['points']),
        'base_scrolled': _stats(projet['scrolls'], lowest=0),
        'char_class': CLASSES.get(projet['race']),
        'rolls': rolls,
        'exo_options': exos_du_build,
        'fm_not_carried': avec_fm,
        'class_is_unknown': projet['race'] not in CLASSES,
    }
