# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Import page: a build from pasted names, tooltips, build links or screenshots."""

import contextlib
import datetime
import hashlib
import logging
import re
import urllib.parse

from django.conf import settings
from django.core import signing
from django.db import Error as DatabaseErrors, transaction
from django.db.models import F
from django.http import HttpResponseRedirect
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.debug import sensitive_post_parameters

from chardata import fashionista_link_import, import_capture
from chardata.build_import import _can_be_worn_twice
from chardata.coaching_view import create_build
from chardata.create_project_view import (is_anon_cant_create, project_cap_refused,
                                          wants_to_publish)
from chardata import (build_link_import, dofusbook_import, dofuscreator_import,
                      dofusdb_import, dracorune_import, fashionista_build)
from chardata.dofusbook_import import ImportError_, MAX_POINTS, read_weapon_forge
from chardata.dofusbook_view import (_classes_for, _place_items,
                                     _preview, _solution_path,
                                     items_that_fit, sex_the_pieces_ask_for)
from chardata.guest_replace import guest_replace_asked
from chardata.lock_forbid import set_stat_overrides
from chardata.middleware import looks_like_a_robot
from chardata.models import CharBaseStats, ImportSourceHit
from chardata.options import get_options, set_options
from chardata.presets import gear_elements, strong_elements
from chardata.rate_limit import hits, note_hit
from chardata.screenshot_reader import OCR_LANGUAGES, language_options
from chardata.text_build_import import (MAX_LIGNES, _jets_de_la_piece, elements_in_a_name,
                                        is_gift_code, read_items, refuse_extra_exos, refused_roll)
from chardata.translation_util import localized_stat_name, stat_label_for_count
from chardata.util import set_response, safe_int
from chardata.version_copy import import_offers, in_version, link_build_in
from chardata import visitor_throttle, worn_additions
from chardata.weapon_forge_text import conversion_line
from chardata.wear_conditions import (class_condition_text, left_out_text,
                                      reasons_not_worn, unusable_condition_text)
from fashionistapulp.dofus_constants import (STATS_NAMES,
                                             max_scroll_for_version)
from fashionistapulp import weapon_forge
from fashionistapulp.exo_options import exo_count, exo_per_item
from fashionistapulp.game_versions import get_game_version, sibling_versions
from fashionistapulp.structure import (fits_the_class, get_current_game_version,
                                       get_structure)
from fashionistapulp.temporix import temporix_only_item_ids
from fashionistapulp.translation import get_supported_language

logger = logging.getLogger(__name__)

MAX_CARACTERES = 40000

NIVEAU_PAR_DEFAUT = 200

# A line that is only an address; a link inside a sentence is text.
_LIEN_AVEC_SCHEME = re.compile(r'^(?:https?://\S+|www\.\S+)$', re.I)

# A bare line's domain shape: a host, optionally followed by a path.
_FORME_HOTE_NU = re.compile(
    r'^(?P<hote>(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,})'
    r'(?P<chemin>[/?#]\S*)?$', re.I)

# Every host a reader answers to, lowercase, short links included.
_HOTES_CONNUS = (set(dofusbook_import.HOSTS) | set(dofusbook_import.SHORT_HOSTS)
                 | set(dofusbook_import.STUFFER_HOSTS)
                 | set(dofusbook_import.ROXX_HOSTS)
                 | set(dofuscreator_import.HOSTS)
                 | set(dofusdb_import.HOSTS))


def _ligne_est_un_lien(candidat):
    """A scheme, a host a reader knows, or any host followed by a path."""
    if _LIEN_AVEC_SCHEME.match(candidat):
        return True
    trouve = _FORME_HOTE_NU.match(candidat)
    if not trouve:
        return False
    if trouve.group('hote').lower() in _HOTES_CONNUS:
        return True
    chemin = trouve.group('chemin')
    return bool(chemin) and chemin.startswith('/')


_HOTES_CONNUS = _HOTES_CONNUS | fashionista_link_import.HOSTS


# Tests replace this to stay off the network
read_build = build_link_import.read


def _version(request):
    return getattr(request, 'game_version', None) or get_current_game_version()


def _url_pour_version(cle):
    """This page under another version's prefix, with the reader's language prefix."""
    from django.urls import reverse, NoReverseMatch
    try:
        return reverse('text_build_import' if cle == 'dofus3'
                       else '%s:text_build_import' % cle)
    except NoReverseMatch:
        prefixe = '' if cle == 'dofus3' else '/' + cle
        return '%s/import/text/' % prefixe


def _raisons_du_lien():
    """One message per reason a link can be refused, naming no site."""
    return {
        'not_a_link': _('We cannot read links from that site yet. Paste the '
                        'item names instead.'),
        'short_link': _('That short link did not lead to a build we can read. '
                        'Open it and paste the full address.'),
        'not_found': _('No public build at that link.'),
        'not_shared': _('No build we can open at that link: it is private or '
                        'was deleted. Check the link, or ask its owner to '
                        'share the build.'),
        'refused': _('That site refused our request.'),
        'unreachable': _('That site could not be reached. Try again later.'),
        'unreadable': _('That site answered something we could not read.'),
        'empty': _('That build came back with no items.'),
        'wrong_version': _('Those items do not exist in that version of the '
                           'game. Check the link.'),
        'bad_link': _('That link is incomplete or damaged. Copy the full '
                      'address again.'),
        'private_build': _('That build is private. Ask its owner to share it '
                           'and send you its link.'),
    }


def separe_les_liens(texte, positions=None):
    """(text without its link lines, [links we read], [links we do not read])."""
    reste, lisibles, illisibles = [], [], []
    for ligne in texte.splitlines():
        candidat = ligne.strip()
        if _ligne_est_un_lien(candidat):
            avant = len(lisibles)
            if fashionista_link_import.parse_link(candidat) is not None:
                # Our home page ends every "Copy as text": not a build, not an unknown site
                if fashionista_link_import.is_build_link(candidat):
                    lisibles.append(candidat)
            elif build_link_import.recognises(candidat):
                lisibles.append(candidat)
            else:
                dedans = lien_dans_le_lien(candidat)
                (lisibles if dedans else illisibles).append(dedans or candidat)
            if positions is not None and len(lisibles) > avant:
                positions.append(len(reste))
        else:
            reste.append(ligne)
    return '\n'.join(reste), lisibles, illisibles


_DECODAGES_MAX = 4

_LIEN_DEDANS = re.compile(r'(?:https?://|www\.)[^\s"\'<>]+', re.I)


def _se_lit(lien):
    return (fashionista_link_import.is_build_link(lien)
            or build_link_import.recognises(lien))


def lien_dans_le_lien(lien):
    """The first readable link wrapped, percent-encoded or not, inside a link from another site, or None; the wrapper is never fetched."""
    texte = lien
    for _passe in range(_DECODAGES_MAX + 1):
        for trouve in _LIEN_DEDANS.finditer(texte, 1):
            entier = trouve.group(0)
            coupe = entier.split('&', 1)[0]
            # Their token can follow another parameter
            avec_jeton = (dofusbook_import.parse_norm_link(entier) is not None
                          or dofusbook_import.parse_stuffer_link(entier) is not None)
            for candidat in (entier, coupe) if avec_jeton else (coupe, entier):
                if _se_lit(candidat):
                    return candidat
        decode = urllib.parse.unquote(texte)
        if decode == texte:
            break
        texte = decode
    return None


_DNS_MAX_LENGTH = 253

_DOMAIN = re.compile(r'^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+'
                     r'(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$')

_INTERNAL_TLDS = frozenset((
    'arpa', 'corp', 'example', 'home', 'internal', 'intranet', 'invalid',
    'lan', 'local', 'localdomain', 'localhost', 'private', 'test'))

# Second levels sold under a two-letter country code, as in bbc.co.uk
_SHORT_SECOND_LEVELS = frozenset((
    'ac', 'co', 'com', 'edu', 'gob', 'gov', 'ltd', 'mil', 'ne', 'net',
    'nom', 'or', 'org', 'plc', 'sch'))

UNKNOWN_SITES_PER_DAY = 200

IMPORT_POST_WINDOW = 3600

IMPORT_POSTS_PER_SESSION = 40

IMPORT_POSTS_PER_ADDRESS = 120

IMPORT_POSTS_PER_ACCOUNT = 120

SENT_LINK_WINDOW = 3600

SENT_LINKS_PER_ADDRESS = 60

MALFORMED_LINKS_PER_ADDRESS = 60

ATTEMPT_SECONDS = 1800

SHOT_SEND_WINDOW = 3600

SHOT_SENDS_PER_SESSION = 10

SHOT_SENDS_PER_ADDRESS = 30

TOKEN_SECONDS = 86400

_TOKEN_SALT = 'chardata.text_build_view.import_count'


def _host_of_link(link):
    """The link's lowercase ASCII host without www., or ''."""
    if not dofusbook_import._SCHEME.match(link):
        link = 'http://' + link
    try:
        host = (urllib.parse.urlsplit(link).hostname or '').rstrip('.')
        host = host.encode('idna').decode('ascii')
    except ValueError:
        return ''
    return host[4:] if host.startswith('www.') else host


def _site_name(link):
    """The site behind a link we cannot read, subdomains dropped, or '' when it has no public name."""
    host = _host_of_link(link)
    if len(host) > _DNS_MAX_LENGTH or not _DOMAIN.match(host):
        return ''
    if host in _HOTES_CONNUS:
        return host
    labels = host.split('.')
    if labels[-1] in _INTERNAL_TLDS:
        return ''
    garde = 3 if (len(labels) > 2 and len(labels[-1]) == 2
                  and labels[-2] in _SHORT_SECOND_LEVELS) else 2
    # retro.dofuscreator.com is not dofuscreator.com
    if '.'.join(labels[-garde:]) in _HOTES_CONNUS and len(labels) == garde + 1:
        return host
    return '.'.join(labels[-garde:])


def _import_source(lisibles, illisibles, link_failed, from_screenshot):
    """(source, host) of one paste: its first readable link, else its first unknown site, else its text."""
    if lisibles:
        return ('link_failed' if link_failed else 'link',
                (fashionista_link_import.SITE
                 if fashionista_link_import.is_build_link(lisibles[0])
                 else build_link_import.site_of(lisibles[0])) or '')
    if illisibles:
        return ('link_unknown',
                next((nom for nom in map(_site_name, illisibles) if nom), ''))
    return ('screenshot' if from_screenshot else 'text', '')


def _add_one(day, version, source, host, field):
    key = {'day': day, 'source': source, 'host': host, 'game_version': version}
    plus_one = {field: F(field) + 1}
    if ImportSourceHit.objects.filter(**key).update(**plus_one):
        return
    if (source in ('link_unknown', 'api') and host
            and ImportSourceHit.objects.filter(day=day, source=source).count()
            >= UNKNOWN_SITES_PER_DAY):
        key['host'] = ''
        if ImportSourceHit.objects.filter(**key).update(**plus_one):
            return
    row, created = ImportSourceHit.objects.get_or_create(defaults={field: 1}, **key)
    if not created:
        ImportSourceHit.objects.filter(pk=row.pk).update(**plus_one)


def _count_import(day, version, source, field):
    """Add one to `field`, attempts or imported, for (source, host); False when the database refused, never raised."""
    # A savepoint only inside a transaction: in autocommit a lost insert race frees its lock at once
    garde = (transaction.atomic() if transaction.get_connection().in_atomic_block
             else contextlib.nullcontext())
    try:
        with garde:
            _add_one(day, version, source[0], source[1], field)
    except DatabaseErrors:
        logger.warning('import source not counted', exc_info=True)
        return False
    return True


def _paste_key(request, page_version, texte):
    """Visitor, page and paste, hashed; blanked once an hour old."""
    visiteur = (request.COOKIES.get(settings.CSRF_COOKIE_NAME)
                or request.session.session_key)
    if not visiteur:
        # A first visit has neither: the CSRF secret this page is about to set
        get_token(request)
        visiteur = request.META.get('CSRF_COOKIE') or ''
    lignes = '\n'.join(ligne.strip() for ligne in texte.strip().splitlines())
    return hashlib.sha256('\n'.join((visiteur, page_version, lignes))
                          .encode('utf-8')).hexdigest()


def _count_attempt(request, page_version, texte, version, source, capture=None):
    """Count the paste unless this visitor sent it lately: (token its confirm step carries or '', attempt id or None, new)."""
    cle = _paste_key(request, page_version, texte)
    try:
        tentative = import_capture.recent(cle, ATTEMPT_SECONDS)
        nouvelle = tentative is None
        if nouvelle:
            tentative = import_capture.start(request, cle, source, page_version,
                                             version, **(capture or {}))
    except DatabaseErrors:
        logger.warning('import attempt not recorded', exc_info=True)
        return '', None, False
    if nouvelle and not _count_import(timezone.localdate(), version, source,
                                      'attempts'):
        with contextlib.suppress(DatabaseErrors):
            tentative.delete()
        return '', None, False
    if nouvelle:
        request.sent_attempt = 'malformed'
    jeton = signing.dumps({'n': tentative.nonce,
                           'd': timezone.localdate(tentative.created).isoformat(),
                           'v': tentative.build_version, 's': tentative.source,
                           'h': tentative.host}, salt=_TOKEN_SALT)
    return jeton, tentative.pk, nouvelle


def _jeton_lu(jeton):
    """(nonce, day, version, (source, host)) the token carries, or None."""
    try:
        lu = signing.loads(jeton, salt=_TOKEN_SALT, max_age=TOKEN_SECONDS)
        return (lu['n'], datetime.date.fromisoformat(lu['d']), lu['v'],
                (lu['s'], lu['h']))
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None


def _count_confirmed(jeton):
    """One import for the preview that issued the token, on that preview's day, whichever worker confirms it first."""
    lu = _jeton_lu(jeton)
    if lu is None:
        return
    nonce, day, version, source = lu
    try:
        premier = import_capture.confirm(nonce)
    except DatabaseErrors:
        logger.warning('import confirm not recorded', exc_info=True)
        return
    # The build came from the item names, not from that site
    if not premier or source[0] == 'link_unknown':
        return
    today = timezone.localdate()
    day = min(max(day, today - datetime.timedelta(days=1)), today)
    _count_import(day, version, source, 'imported')


def _build_deja_fait(request, jeton, formulaire):
    """The build a first confirm of that preview already made for this visitor with the class and level posted again, or None."""
    lu = _jeton_lu(jeton) if jeton else None
    if lu is None:
        return None
    try:
        return import_capture.build_already_made(
            request, lu[0], formulaire.get('char_class') or '',
            safe_int(formulaire.get('level'), None), lu[2])
    except DatabaseErrors:
        logger.warning('import build not looked up', exc_info=True)
        return None


def _retiens_le_build(request, jeton, char):
    lu = _jeton_lu(jeton) if jeton else None
    if lu is not None:
        import_capture.remember_build(request, lu[0], char.id)


def _caracteristiques_pour_apercu(lu):
    """[{name, points, scrolled}] for the preview."""
    lignes = []
    for nom, _cle in STATS_NAMES:
        points = lu['base_points'].get(nom, 0)
        parchos = lu['base_scrolled'].get(nom, 0)
        if points or parchos:
            lignes.append({'name': localized_stat_name(nom),
                           'points': points, 'scrolled': parchos})
    return lignes


def _parchos_non_dits(parchos, complet):
    """What the source leaves out of the scrolls: {'all'} or {'names'}, None when it states the six."""
    absents = [] if complet else [nom for nom, _cle in STATS_NAMES if nom not in parchos]
    if not absents:
        return None
    return {'all': len(absents) == len(STATS_NAMES),
            'names': ', '.join(str(localized_stat_name(nom)) for nom in absents)}


def _ecrit_les_caracteristiques(char, points, parchos, complet=False):
    """Write spent points and scrolls; a scroll the source does not state stays as create_build set it."""
    if not points and not parchos and not complet:
        return
    plafond = max_scroll_for_version(char.game_version, char.level)
    for nom, _cle in STATS_NAMES:
        depenses = min(max(0, points.get(nom, 0)), MAX_POINTS)
        dit = complet or nom in parchos
        if not depenses and not dit:
            continue
        # create_build already made one row per stat
        ligne, _neuve = CharBaseStats.objects.get_or_create(
            char=char, stat=nom,
            defaults={'total_value': 0, 'scrolled_value': 0})
        parcho = min(max(0, parchos.get(nom, 0)), plafond) if dit else ligne.scrolled_value
        # total_value holds both, scrolled_value the scroll part
        ligne.total_value = depenses + parcho
        ligne.scrolled_value = parcho
        ligne.save()


def _langue_ocr(formulaire):
    langue = formulaire.get('ocr_language') or ''
    return langue if langue in dict(OCR_LANGUAGES) else ''


def _reponse(request, params, formulaire=None):
    """The page, with what every state of it shares."""
    formulaire = request.POST if formulaire is None else formulaire
    params.setdefault('ocr_languages',
                      language_options(get_supported_language()))
    params.setdefault('partner_sites',
                      build_link_import.partner_sites(_version(request)))
    params.setdefault('used_screenshot', bool(params.get('text'))
                      and formulaire.get('used_screenshot') == '1')
    params.setdefault('ocr_language', _langue_ocr(formulaire)
                      if params['used_screenshot'] else '')
    params.setdefault('publish_default', wants_to_publish(request))
    params.setdefault('shot_notice', getattr(request, 'import_shot_notice', None))
    # Only a sent build posts elsewhere; its address carries the build
    if params.get('form_action'):
        params.setdefault('noindex', True)
        params.setdefault('canonical_path', params['form_action'])
        params.setdefault('hreflang_urls', {})
    return set_response(request, 'chardata/text_build.html', params)


_ALREADY_ON_THE_PAGE = frozenset((
    'unknown_item', 'item_from_another_game', 'slot_full', 'already_placed',
    'unequippable_item', 'item_for_another_class', 'unknown_stat', 'stat_out_of_range'))


def _warnings_to_show(build):
    return list(dict.fromkeys(warning['message'] for warning in build.get('warnings') or ()
                              if warning['code'] not in _ALREADY_ON_THE_PAGE
                              and not (warning['code'] == 'exo_not_on_piece'
                                       and '.stats[' in warning.get('path', ''))))


def _pieces_du_lien(build, structure, version):
    """([pieces], {item id: {stat id: value}}, [refused rolls]) for a link's items."""
    jets_par_piece = build.get('rolls') or {}
    pieces, overrides, refuses = [], {}, []
    for index, piece in enumerate(_preview(build)):
        item = structure.get_item_by_id(piece['id'])
        # A link line on a stat the piece lacks is an exo, not an OCR misread
        appliques, detail = _jets_de_la_piece(
            structure, item, jets_par_piece.get(piece['id']) or [], version,
            lignes_ajoutees=True)
        pieces.append({'name': piece['name'], 'approximate': False,
                       'rolls': detail, 'id': piece['id'],
                       'classes': tuple(getattr(item, 'classes', ())),
                       'out_of_range': any(d['out_of_range'] for d in detail)})
        if index in build.get('different_rolls', ()):
            pieces[-1]['different_rolls'] = True
        if appliques:
            overrides[piece['id']] = appliques
        for d in detail:
            if not d['applied']:
                refuses.append(refused_roll(piece['name'], d))
    return pieces, overrides, refuses


def _with_its_limit(structure, roll):
    from chardata.inventory_view import refused_rolls_text
    return dict(roll, reason=refused_rolls_text(structure, {roll['key']: roll['limit']})
                if roll['limit'] is not None else '')


def _nom_de_leur_code(structure, code, count=0):
    """Their stat code in the reader's language, in the singular for a count of one, or the code itself when unknown."""
    from chardata.dofusbook_import import FM_CODES
    stat = structure.get_stat_by_key(FM_CODES.get(code) or '')
    if stat is None:
        return code
    return stat_label_for_count(stat.name, count, structure.game_version)


# Exo options a link sets, with the word the page shows
_EXOS = (('ap_exo', 'AP'), ('mp_exo', 'MP'), ('range_exo', 'Range'))


def _exos_du_lien(build):
    """Build-wide exo options the link sets, in the reader's language, with the piece count past one."""
    portees = build.get('exo_options') or {}
    exos = []
    for option, mot in _EXOS:
        nombre = exo_count(portees.get(option))
        if nombre:
            exos.append(_(mot) if nombre == 1 else '%s (%d)' % (_(mot), nombre))
    return exos


def _pose_les_exos(char, build):
    """Set the link's exo options; call before _place_items, which reads them."""
    portees = build.get('exo_options')
    if portees is None:
        return
    options = get_options(char)
    par_piece = exo_per_item(char.game_version)
    # Off included: a new level 200 build starts with AP and MP exo on
    for option, _mot in _EXOS:
        valeur = portees.get(option)
        if par_piece:
            options[option] = exo_count(valeur)
        else:
            # 'gelano' wears Gelano (#1), whose MP is not an exo
            options[option] = valeur if valeur == 'gelano' else bool(valeur)
    set_options(char, options)


def _exos_du_texte(lus):
    """The Exos line's options, worded as _exos_du_lien words a link's."""
    return _exos_du_lien({'exo_options': lus}) if lus else []


def _pose_les_exos_du_texte(char, lus):
    """Set the options the Exos line names, after the link's; call before _place_items."""
    if not lus:
        return
    options = get_options(char)
    par_piece = exo_per_item(char.game_version)
    for option, nombre in lus.items():
        options[option] = nombre if par_piece else nombre > 0
    set_options(char, options)


def _pieces_left_out(build, structure):
    """The link's pieces left out because the game lets no one, or not this class, wear them."""
    language = get_supported_language()
    pieces = []
    for item_id in build.get('not_wearable') or []:
        item = structure.get_item_by_id(item_id)
        if item is None:
            continue
        pieces.append({'name': structure.get_item_name_in_language(item, language)
                       or item.name,
                       'approximate': False, 'rolls': [], 'id': item_id,
                       'classes': tuple(getattr(item, 'classes', ())),
                       'out_of_range': False})
    return pieces


def _forgemagie_laissee(build, structure, langue):
    """Link forgemagie no piece here can take: (build-wide lines, lines with no key)."""
    global_ = []
    for code, valeur in sorted((build.get('fm_global') or {}).items()):
        if not isinstance(valeur, int) or isinstance(valeur, bool):
            continue
        global_.append('%d %s' % (valeur, _nom_de_leur_code(structure, code, valeur)))
    sans_cle = []
    for item_id, code, valeur in build.get('fm_unmapped') or []:
        item = structure.get_item_by_id(item_id)
        nom = ((structure.get_item_name_in_language(item, langue) or item.name)
               if item is not None else str(item_id))
        sans_cle.append('%s: %s %d' % (nom, code, valeur))
    return global_, sans_cle


@sensitive_post_parameters('text')
def text_build(request):
    """GET shows the form, POST reads it, confirm creates the build."""
    texte = (request.POST.get('text') or '')[:MAX_CARACTERES]
    version_page = _version(request)

    if request.method != 'POST' or not texte.strip():
        return _reponse(request, {
            'text': '',
            'version_label': get_game_version(version_page).label,
            'login_problem': is_anon_cant_create(request),
        })
    limits = (('import-post', IMPORT_POST_WINDOW, IMPORT_POSTS_PER_SESSION, IMPORT_POSTS_PER_ADDRESS)
              if request.user.is_anonymous else
              ('import-post-account', IMPORT_POST_WINDOW, IMPORT_POSTS_PER_ACCOUNT, 3 * IMPORT_POSTS_PER_ACCOUNT))
    if visitor_throttle.reached(request, *limits):
        return _reponse(request, {
            'text': texte,
            'version_label': get_game_version(version_page).label,
            'error': _('Too many checks from your address. Wait a few minutes.'),
            'login_problem': is_anon_cant_create(request),
        })
    visitor_throttle.note(request, *limits)
    return _lis(request, texte, version_page, request.POST)


def _garde_les_captures(request, tentative):
    """Keep on the attempt the screenshots sent with this very post, when the reader ticked the box."""
    envoyees = request.FILES.getlist('shot')
    if (not tentative or not envoyees or request.POST.get('shot_consent') != '1'
            or not import_capture.keeps_content()):
        return
    limits = ('import-shot', SHOT_SEND_WINDOW, SHOT_SENDS_PER_SESSION,
              SHOT_SENDS_PER_ADDRESS)
    if visitor_throttle.reached(request, *limits):
        return
    visitor_throttle.note(request, *limits)
    try:
        _gardees, plein = import_capture.store_images(tentative, envoyees)
    except DatabaseErrors:
        logger.warning('import screenshots not kept', exc_info=True)
        return
    if plein:
        request.import_shot_notice = _(
            'We already have all the screenshots we can keep today, so yours '
            'was not sent. Your import is not affected.')


def _sent_link_limits(request):
    from chardata.fashionista_build_view import _caller
    address = _caller(request)
    return {'read': ('sent-link-ip:%s' % address, SENT_LINKS_PER_ADDRESS),
            'malformed': ('sent-malformed-ip:%s' % address, MALFORMED_LINKS_PER_ADDRESS)}


def sent_link_limit_reached(request):
    return any(hits(key, SENT_LINK_WINDOW) >= ceiling
               for key, ceiling in _sent_link_limits(request).values())


def note_sent_link(request):
    kind = getattr(request, 'sent_attempt', None)
    if kind:
        note_hit(_sent_link_limits(request)[kind][0], SENT_LINK_WINDOW)


def sent_build_limited(request):
    version_page = _version(request)
    response = _reponse(request, {
        'text': '',
        'version_label': get_game_version(version_page).label,
        'error': fashionista_build.message('rate_limited'),
        'form_action': _url_pour_version(version_page),
        'login_problem': is_anon_cant_create(request),
    }, formulaire={})
    response.status_code = 429
    return response


def sent_build(request, texte):
    """The preview of a build another site sent; its forms post to the import page, nothing is created here."""
    version_page = _version(request)
    return _lis(request, texte, version_page, {},
                action=_url_pour_version(version_page))


def _envoi_illisible():
    return _('The site that sent this build sent something we cannot read.')


def sent_build_refused(request, code, contenu=''):
    """The import page with the reason a sent build could not be decoded."""
    version_page = _version(request)
    if request.method != 'HEAD' and not looks_like_a_robot(request):
        _jeton, tentative, nouvelle = _count_attempt(
            request, version_page, contenu or code, version_page, ('api', ''),
            {'text': contenu})
        if nouvelle:
            import_capture.note(tentative, 'error', reason=code)
    return _reponse(request, {
        'text': '',
        'version_label': get_game_version(version_page).label,
        'error': _envoi_illisible(),
        'error_detail': fashionista_build.message(code),
        'form_action': _url_pour_version(version_page),
        'login_problem': is_anon_cant_create(request),
    }, formulaire={})


def _lis_le_lien(request, url):
    """The build behind a readable link, ours or a partner site's; raises ImportError_."""
    if fashionista_link_import.is_build_link(url):
        return fashionista_link_import.read(url, request, get_supported_language())
    return read_build(url)


def _second_rings(from_text, item_ids, version):
    """The rings the text gives twice and the build once, to place last so none takes the slot of another ring."""
    structure = get_structure(version)
    second = []
    for item_id in dict.fromkeys(from_text):
        if from_text.count(item_id) < 2 or item_ids.count(item_id) > 1:
            continue
        item = structure.get_item_by_id(item_id)
        if _can_be_worn_twice(structure, item, structure.get_type_name_by_id(item.type), version):
            second.append(item_id)
    return second


def _resume(lu, item_ids, laissees, build, lien_a_nous_laisse):
    """What the reader made of a paste, in counts: what the failures page shows next to it."""
    resume = {
        'items': len(item_ids),
        'from_link': len(build['item_ids']) if build else 0,
        'from_text': len(lu['item_ids']),
        'approximate': sum(1 for piece in lu['matched'] if piece.get('approximate')),
        'ignored': len(laissees),
        'truncated': bool(lu['truncated']),
        'stat_language': lu['stat_language'] or '',
        'char_class': lu['char_class'] or (build.get('char_class') if build else '') or '',
        'level': lu['char_level'] or (build.get('level') if build else None),
    }
    if build:
        resume['missing'] = len(build.get('missing') or [])
    if lien_a_nous_laisse:
        resume['own_link_failed'] = lien_a_nous_laisse
    return resume


def _autre_jeu(request, texte, source, ici, action, formulaire):
    """The refusal of a build another version's page reads, with the way there."""
    return _reponse(request, {
        'text': texte,
        'version_label': get_game_version(ici).label,
        'error': _('This build comes from %(source)s and you are on '
                   '%(here)s. The same name can be a different item in '
                   'each game, so nothing was read.')
                 % {'source': get_game_version(source).label,
                    'here': get_game_version(ici).label},
        'other_version_url': _url_pour_version(source),
        'other_version_label': get_game_version(source).label,
        'form_action': action,
        'login_problem': is_anon_cant_create(request),
    }, formulaire)


def _no_wearable_piece(request, text, version, action, form, names):
    return _reponse(request, {
        'text': text,
        'version_label': get_game_version(version).label,
        'error': ', '.join(names),
        'error_detail': left_out_text([unusable_condition_text()]),
        'form_action': action,
        'login_problem': is_anon_cant_create(request),
    }, form)


def _lis(request, texte, version_page, formulaire, action=None):
    """Read a paste; formulaire holds the confirm step's fields, empty for a preview only."""
    from_screenshot = formulaire.get('used_screenshot') == '1'
    counted = request.method != 'HEAD' and not looks_like_a_robot(request)

    # The confirm step posts the same text again and is not a new attempt
    jeton = ((formulaire.get('count_token') or '')
             if formulaire.get('confirm') else '')
    deja = _build_deja_fait(request, jeton, formulaire)
    if deja is not None:
        return HttpResponseRedirect(_solution_path(deja))

    # 1. A sent build, or the first readable link, decides the version
    envoye = fashionista_build.looks_sent(texte)
    lu = None
    build = None
    lien_erreur = None
    lien_a_nous_laisse = None
    if envoye:
        reste, lisibles, illisibles = '', [], []
        try:
            build = fashionista_build.read_build(texte, get_supported_language())
        except ImportError_ as erreur:
            lien_erreur = erreur
    else:
        positions = []
        reste, lisibles, illisibles = separe_les_liens(texte, positions)
        if positions and positions[0]:
            lu = read_items(reste, version_page, get_supported_language())
            if lu['second_build'] and positions[0] >= lu['second_line']:
                lu['ignored'].extend(lisibles)
                lisibles = []
        if lisibles:
            try:
                build = _lis_le_lien(request, lisibles[0])
            except ImportError_ as erreur:
                lien_erreur = erreur
    premier_lien = (lisibles or illisibles or [''])[0]
    liens_en_plus = lisibles[1:]
    # Our share text still reads from its names once its link is no longer shared
    if (lien_erreur is not None and not envoye and reste.strip()
            and fashionista_link_import.is_build_link(lisibles[0])):
        lien_a_nous_laisse = lien_erreur.reason
        lien_erreur = None
        lisibles = []

    tentative = None
    if counted and not formulaire.get('confirm'):
        if envoye:
            hote = (build['source_host'] if build
                    else getattr(lien_erreur, 'source', ''))
            source = (('api_example', '') if import_capture.is_example(hote)
                      else ('api', hote))
        else:
            source = _import_source(lisibles, illisibles,
                                    lien_erreur is not None, from_screenshot)
        jeton, tentative, nouvelle = _count_attempt(
            request, version_page, texte,
            build['game_version'] if build else version_page, source,
            {'text': texte, 'link': premier_lien,
             'ocr_language': _langue_ocr(formulaire) if from_screenshot else ''})
        if from_screenshot:
            _garde_les_captures(request, tentative)
        if not nouvelle:
            tentative = None

    if lien_erreur is not None:
        import_capture.note(tentative, 'error', reason=lien_erreur.reason,
                            http_status=getattr(lien_erreur, 'status', None),
                            unread={'links': illisibles})
        autre = fashionista_build.game_named(texte) if envoye else None
        if autre is not None and lien_erreur.reason == 'unknown_game':
            return _autre_jeu(request, texte, autre, version_page, action, formulaire)
        raisons = _raisons_du_lien()
        refused = getattr(lien_erreur, 'temporix_only', None)
        if refused:
            return _no_wearable_piece(request, texte, version_page, action, formulaire, refused)
        return _reponse(request, {
            'text': texte,
            'version_label': get_game_version(version_page).label,
            'error': (_envoi_illisible() if envoye
                      else raisons.get(lien_erreur.reason, raisons['unreadable'])),
            'error_detail': (fashionista_build.message(lien_erreur.reason)
                             if envoye else None),
            'form_action': action,
            'login_problem': is_anon_cant_create(request),
        }, formulaire)
    if (build and not envoye and build['game_version'] != version_page
            and version_page in sibling_versions(build['game_version'])):
        build = link_build_in(build, version_page, get_supported_language())
    version = build['game_version'] if build else version_page

    # 2. The text, in the link's version or else the page's
    if lu is None or version != version_page:
        lu = read_items(reste, version, get_supported_language())
    annoncee = lu['stated_version']
    if (annoncee and annoncee != version
            and annoncee not in sibling_versions(version)):
        import_capture.note(tentative, 'error', reason='stated_version',
                            summary={'stated_version': annoncee})
        return _autre_jeu(request, texte, annoncee, version, action, formulaire)

    # 3. Link items first, then text items, no duplicates
    ids_du_lien = list(build['item_ids']) if build else []
    item_ids = list(ids_du_lien)
    for item_id in lu['item_ids']:
        if item_id not in item_ids:
            item_ids.append(item_id)
    item_ids += _second_rings(lu['item_ids'], item_ids, version)
    laissees = list(lu['ignored']) + liens_en_plus
    if item_ids and tentative:
        request.sent_attempt = 'read'

    if not item_ids:
        # Only an unreadable link pasted: say so, not "no item"
        if illisibles and not lu['ignored']:
            raison = 'not_a_link'
            erreur = _raisons_du_lien()['not_a_link']
        elif is_gift_code(texte):
            raison = 'gift_code'
            erreur = _('This looks like an Ankama gift code, not a build. Gift '
                       'codes are redeemed on your Ankama account, not here.')
        else:
            raison = 'no_item'
            erreur = _('No item in that text matched our catalogue for this '
                       'version. Check the game version at the top, and that '
                       'the item names are on their own lines.')
        import_capture.note(tentative, 'error', reason=raison,
                            unread={'ignored': laissees, 'links': illisibles},
                            summary=_resume(lu, item_ids, laissees, build,
                                            lien_a_nous_laisse))
        return _reponse(request, {
            'text': texte,
            'version_label': get_game_version(version).label,
            'error': erreur,
            'ignored': laissees[:12],
            'unreadable_links': illisibles[:12],
            'form_action': action,
            'login_problem': is_anon_cant_create(request),
        }, formulaire)

    # Class and level from the text when it has them (our export's header)
    offered = [key for key, _name in _classes_for(version)]
    char_class = formulaire.get('char_class') or ''
    if not char_class and lu['char_class'] in offered:
        char_class = lu['char_class']
    # A link's class, when it names exactly one
    if not char_class and build and build.get('char_class') in offered:
        char_class = build['char_class']
    niveau_lu = lu['char_level'] or (build['level'] if build else None)
    niveau = safe_int(formulaire.get('level'), niveau_lu or NIVEAU_PAR_DEFAUT)

    # Base stats: the link's first, the text's on top
    points = dict(build.get('base_points') or {}) if build else {}
    parchos = dict(build.get('base_scrolled') or {}) if build else {}
    complet = bool(build and build.get('base_stats_complete'))
    if build and not complet:
        # That site leaves its zeros out
        for nom in points:
            parchos.setdefault(nom, 0)
    points.update(lu['base_points'])
    parchos.update(lu['base_scrolled'])
    caracteristiques = dict(lu, base_points=points, base_scrolled=parchos)

    lien = None
    pieces_du_lien, overrides_du_lien, refuses_du_lien = [], {}, []
    forge_choice, forge_unread = (read_weapon_forge(build, version) if build
                                  else ({}, []))
    if build and build.get('weapon_forge'):
        forge_choice.update(build['weapon_forge'])
    if not forge_choice:
        forge_choice = lu['weapon_forge']
    if build:
        build = dracorune_import.rejected_as_rolls(build, version)
        structure = get_structure(version)
        langue = get_supported_language()
        pieces_du_lien, overrides_du_lien, refuses_du_lien = _pieces_du_lien(
            build, structure, version)
        # Pieces whose link forgemagie we do not carry
        sans_fm = []
        for item_id in build.get('fm_not_carried') or []:
            item = structure.get_item_by_id(item_id)
            if item is not None:
                sans_fm.append(structure.get_item_name_in_language(item, langue)
                               or item.name)
        fm_global, fm_sans_cle = _forgemagie_laissee(build, structure, langue)
        lien = {'name': build['name'],
                'version_label': get_game_version(version).label,
                'level': build['level'],
                'missing': build['missing'],
                'warnings': _warnings_to_show(build),
                'fm_not_carried': sans_fm,
                'fm_global': fm_global,
                'fm_weapon': bool(forge_unread),
                'fm_weapon_codes': forge_unread,
                'weapon_forge': [conversion_line(version, kind, element, tier)
                                 for kind, element, tier
                                 in weapon_forge.applied(forge_choice)],
                'fm_unmapped': fm_sans_cle,
                'exos': _exos_du_lien(build),
                'version_differs': version != version_page,
                'sent': bool(build.get('sent')),
                'back_url': build.get('back_url'),
                'back_host': build.get('back_host'),
                'wrong_game': build.get('wrong_game') or [],
                'left_out': build.get('left_out') or [],
                'worn_twice': build.get('worn_twice') or []}
        if build.get('transcendences'):
            lien['transcendences'] = worn_additions.rune_names(build['transcendences'],
                                                               version, langue)
        if build.get('dracorunes') or build.get('dracorunes_unread'):
            valides, illisibles_runes = dracorune_import.checked(build, version)
            if valides:
                lien['dracorunes'] = dracorune_import.rune_names(valides, version, langue)
            if illisibles_runes:
                lien['dracorunes_unread'] = dracorune_import.item_names(
                    illisibles_runes, version, langue)

    # Rolls: the link's first, the text's on top for the same piece
    overrides = {}
    for source in (overrides_du_lien, lu['overrides']):
        for item_id, par_piece in source.items():
            overrides.setdefault(item_id, {}).update(par_piece)
    refuses = refuses_du_lien + lu['refused_rolls']
    class_ok = char_class in offered
    for piece, item_id in zip(lu['matched'], lu['item_ids']):
        piece.setdefault('id', item_id)
    structure = get_structure(version)
    temporix = (build or {}).get('temporix') or lu['temporix']
    banned = set() if temporix else temporix_only_item_ids(structure)
    if banned:
        item_ids = [item_id for item_id in item_ids if item_id not in banned]
        if not item_ids:
            names = [piece['name'] for piece in pieces_du_lien + lu['matched']]
            return _no_wearable_piece(request, texte, version_page, action, formulaire, names)
        for item_id in banned:
            overrides.pop(item_id, None)
    for piece in lu['matched']:
        item_id = piece['id']
        if item_id in overrides_du_lien and item_id in overrides:
            extra = refuse_extra_exos(structure, structure.get_item_by_id(item_id),
                                      overrides[item_id], piece['rolls'])
            refuses.extend(refused_roll(piece['name'], line) for line in extra)
    left_out_pieces = _pieces_left_out(build, structure) if build else []
    trouvees = pieces_du_lien + left_out_pieces + lu['matched']
    sex = sex_the_pieces_ask_for(structure, [
        item_id for item_id in item_ids
        if not class_ok or fits_the_class(structure.get_item_by_id(item_id),
                                          char_class)],
        default=build.get('gender', 0) if build else lu['gender'] or 0)
    non_portees = []
    for piece in trouvees:
        if piece.get('classes'):
            piece['class_text'] = class_condition_text(piece['classes'])
        item = structure.get_item_by_id(piece['id']) if piece.get('id') else None
        reasons = (reasons_not_worn(version, item, gender=sex, char_name='')
                   if item is not None else [])
        if piece.get('id') in banned:
            reasons.append(unusable_condition_text())
        if reasons:
            non_portees.append((piece['name'], left_out_text(reasons)))
    autre_classe = [piece['name'] for piece in trouvees
                    if class_ok and piece.get('classes')
                    and char_class not in piece['classes']]

    if not formulaire.get('confirm') or not class_ok:
        gardes, sans_place = items_that_fit(
            structure, item_ids, char_class if class_ok else None, sex, temporix=temporix)
        noms_sans_place = [structure.get_item_name_in_language(
            structure.get_item_by_id(item_id), get_supported_language()) for item_id in sans_place]
        import_capture.note(tentative, 'previewed', unread={
            'ignored': laissees, 'links': illisibles,
            'missing': [str(nom) for nom in (lien or {}).get('missing') or []],
            'missing_ankama_ids': (build.get('missing_ankama_ids') or []) if build else [],
            'refused_rolls': ['%s: %s %s' % (roll['name'], roll['value'], roll['stat'])
                              for roll in refuses],
            'fm_unmapped': (lien or {}).get('fm_unmapped') or [],
            'fm_not_carried': (lien or {}).get('fm_not_carried') or [],
            'wrong_game': [str(nom) for nom in (lien or {}).get('wrong_game') or []],
            'left_out': (lien or {}).get('left_out') or [],
        }, summary=_resume(lu, item_ids, laissees, build, lien_a_nous_laisse))
        return _reponse(request, {
            'sibling_offers': ([] if envoye else
                               import_offers(reste, version, get_supported_language(),
                                             build)),
            'text': texte,
            'confirm': True,
            'version_label': get_game_version(version).label,
            'link': lien,
            'matched': [piece for piece in trouvees if piece['id'] in gardes],
            'not_worn': non_portees,
            'other_class': autre_classe,
            'ignored': laissees[:12],
            'ignored_total': len(laissees),
            'unreadable_links': illisibles[:12],
            'truncated': lu['lines_cut'],
            'left_out': lu['left_out'] + noms_sans_place,
            'second_build': lu['second_build'],
            'max_lines': MAX_LIGNES,
            'refused_rolls': [roll for roll in refuses if not roll['too_large']][:12],
            'oversized_rolls': [_with_its_limit(structure, roll) for roll in refuses if roll['too_large']][:12],
            'level': niveau,
            'char_class': char_class,
            'base_points': _caracteristiques_pour_apercu(caracteristiques),
            'scrolls_not_given': _parchos_non_dits(parchos, complet),
            'text_exos': _exos_du_texte(lu['exo_options']),
            'text_beside': [] if build else lu['lines_beside'],
            'classes': _classes_for(version),
            'class_error': (_('Choose a class before bringing this build in.')
                            if formulaire.get('confirm') and not class_ok
                            else None),
            'count_token': jeton,
            'form_action': action,
            'login_problem': is_anon_cant_create(request),
        }, formulaire)

    refused = project_cap_refused(request, version) or guest_replace_asked(request, version)
    if refused is not None:
        return refused

    nom = (build and build['name']) or lu['name'] or _('Imported build')
    elements = (strong_elements({cle: points.get(nom_stat, 0) for nom_stat, cle in STATS_NAMES})
                or lu['elements']
                or elements_in_a_name(build and build['name'], char_class, version)
                or gear_elements(get_structure(version), item_ids, char_class, niveau, version,
                                 overrides))
    with in_version(version):
        char = create_build(request, char_class, niveau, elements, version, name=nom,
                            gender=sex, private=bool(build and build.get('private')))
    if forge_choice:
        char.weapon_forge = weapon_forge.write_choice(forge_choice)
        char.save(update_fields=['weapon_forge'])
    _ecrit_les_caracteristiques(char, points, parchos, complet=complet)
    if build:
        _pose_les_exos(char, build)
    _pose_les_exos_du_texte(char, lu['exo_options'])
    worn_additions.set_options(char, build, lu)
    # Never 'generated': the solver did not produce these items
    _place_items(char, item_ids,
                 origin='dofusbook' if build else 'pasted_text')
    worn_additions.put_on_solution(char, worn_additions.merged(build, lu))
    if build:
        worn_additions.set_look(char, build.get('look'))
    # After _place_items: its set_minimal_solution would overwrite the overrides
    if overrides:
        set_stat_overrides(char, overrides)
    if counted:
        _count_confirmed(jeton)
    _retiens_le_build(request, jeton, char)
    logger.info('imported %d items (%d from a link) and %d rolled stats '
                'into char %s', len(item_ids), len(ids_du_lien),
                sum(len(v) for v in overrides.values()), char.id)
    return HttpResponseRedirect(_solution_path(char))
