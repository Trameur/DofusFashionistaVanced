# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Read a whole build from pasted text: item names, tooltips and rolls."""

import itertools
import re
from functools import lru_cache

from django.utils.translation.trans_real import translation

from chardata.fashionista_build import MAX_STAT_VALUE
from chardata.forgemagie_view import (_closest_pool_entry, _normalized_text,
                                      _search_level, _search_types)
from chardata.inventory_view import _ocr_normalize, _ocr_stat_lexicon
from chardata.spell_reference import get_spell_reference
from chardata.stat_range import get_stat_range
from chardata.text_build_loose_names import Noms, mots, noms_de
from chardata.translation_util import (LOCALIZED_CHARACTER_CLASSES,
                                       localized_stat_name)
from fashionistapulp.dofus_constants import (SLOTS, STATS_NAMES,
                                            TYPE_NAME_TO_SLOT_NUMBER, slots_for)
from fashionistapulp.game_versions import GAME_VERSIONS, version_keys
from fashionistapulp.model import Model
from fashionistapulp.structure import get_structure

# Shorter lines are a substring of too many names
MIN_LIGNE = 5

MAX_LIGNES = 300

# Lines that get the slow closest-name search; the rest are reported as ignored
MAX_CLOSEST_NAME_SEARCHES = 40

# Longest piece cut in two to look for two names in it
MAX_MOTS_COUPES = 8

# The slots every version has; read_items caps at slots_for(version)
MAX_OBJETS = len(SLOTS)

# Going over the item's value on these stats is an exo
EXO_STAT_KEYS = Model._EXO_STAT_KEYS


# Languages an item name can come in, tried in this order after the reader's
LANGUES = ('en', 'fr', 'es', 'pt', 'de')


def _pool(structure, language):
    """(fuzzy pool in the reader's language, exact index per language)."""
    # Per language: "robotas" is Bedazzling Boots in one, Roboots in another
    niveau = _search_level(structure)
    vus = set()
    pool = []
    index = {langue: {} for langue in LANGUES}
    index['_interne'] = {}
    for type_name in _search_types(structure, True):
        for item in structure.get_unique_items_by_type_and_level(type_name,
                                                                 niveau):
            if item.id in vus or item.removed:
                continue
            vus.add(item.id)
            nom = structure.get_item_name_in_language(item, language)
            entree = (_normalized_text(nom), item, nom, type_name)
            pool.append(entree)
            for langue in LANGUES:
                cle = _normalized_text(
                    structure.get_item_name_in_language(item, langue))
                if cle:
                    index[langue].setdefault(cle, entree)
            # Older "Copy as text" exports wrote the internal name
            interne = _normalized_text(item.name)
            if interne:
                index['_interne'].setdefault(interne, entree)
    return pool, index


def _entree_exacte(requete, index, language):
    """Whole-name match, reader's language first; None if other languages disagree."""
    trouve = index.get(language, {}).get(requete)
    if trouve is not None:
        return trouve
    candidats = []
    for autre in LANGUES + ('_interne',):
        if autre == language:
            continue
        entree = index.get(autre, {}).get(requete)
        if entree is not None:
            candidats.append(entree)
    if not candidats:
        return None
    premier = candidats[0]
    if any(c[1].id != premier[1].id for c in candidats):
        return None
    return premier


def _mots_traduits(msgids):
    """The msgids and their translations in the five languages, longest first."""
    from django.utils.translation import gettext, override
    mots = set()
    for msgid in msgids:
        if not msgid:
            continue
        mots.add(msgid)
        for langue in LANGUES:
            with override(langue):
                mot = gettext(msgid)
                if mot:
                    mots.add(mot)
    # Longest first so a word inside another one does not win
    return sorted(mots, key=len, reverse=True)


# Slot prefix of our own export, "Hat: Creaking Tree Hat", in any language
_PREFIXE_EMPLACEMENT = re.compile(
    r'^(%s)\s*:\s*(.+)$'
    % '|'.join(re.escape(mot)
               for mot in _mots_traduits(sorted(TYPE_NAME_TO_SLOT_NUMBER))),
    re.I)


def _mots_de_niveau():
    """The header's "lvl" word in the five languages."""
    return _mots_traduits(['lvl'])


# Level written after a name: "(niv. 200)", "Lvl 60", "- nivel 200"
_SUFFIXE_NIVEAU = None

# Set count after a name, "(2/8)"
_SUFFIXE_COMPTE = re.compile(r'\s*[(\[]\s*\d{1,2}\s*/\s*\d{1,2}\s*[)\]]\s*$')

_SEPARATEURS = re.compile(r'\s*[,;|]\s*')

_PUCE = re.compile(r'^[-*]+\s*')


def _suffixe_niveau():
    global _SUFFIXE_NIVEAU
    if _SUFFIXE_NIVEAU is None:
        mots = {_normalized_text(mot) for mot in _mots_de_niveau()}
        mots.update(('lvl', 'lv', 'level', 'niv', 'niveau', 'nivel', 'nv', 'stufe'))
        _SUFFIXE_NIVEAU = re.compile(
            r'(?:\s*[-,(\[]\s*|\s+)(?:%s)\.?\s*:?\s*\d{1,3}\s*[)\]]?\s*$'
            % '|'.join(re.escape(mot) for mot in sorted(mots, key=len, reverse=True)
                       if mot))
    return _SUFFIXE_NIVEAU


_ENTETE_INFOBULLE = None


def _entete_infobulle():
    """The level line under a name in a game tooltip, "Niveau 102 + Amulette", never a name."""
    global _ENTETE_INFOBULLE
    if _ENTETE_INFOBULLE is None:
        mots = {_normalized_text(mot) for mot in _mots_de_niveau()}
        mots.update(('level', 'niveau', 'nivel', 'stufe'))
        _ENTETE_INFOBULLE = re.compile(
            r'\b(?:%s)\.?\s*\d{1,3}\s*\+'
            % '|'.join(re.escape(mot) for mot in sorted(mots, key=len, reverse=True)
                       if mot))
    return _ENTETE_INFOBULLE


def _sans_suffixe(requete):
    """The normalised name without a level or set count written after it."""
    while True:
        nue = _SUFFIXE_COMPTE.sub('', _suffixe_niveau().sub('', requete)).strip()
        if nue == requete:
            return nue
        requete = nue


def _classes_par_nom():
    """{lowercase class name: internal name}, in the five languages."""
    from django.utils.translation import override
    par_nom = {}
    for interne in LOCALIZED_CHARACTER_CLASSES:
        par_nom[interne.lower()] = interne
    for langue in LANGUES:
        with override(langue):
            for interne, nom in LOCALIZED_CHARACTER_CLASSES.items():
                par_nom.setdefault(str(nom).lower(), interne)
    return par_nom


# Export header "My Cra - Cra lvl 200 - Retro", version optional, read from the end
_ENTETE = re.compile(
    r'-\s+(\S+)\s+(?:%s)\s+(\d{1,3})(?:\s+-\s+(\S(?:.*\S)?))?\s*$'
    % '|'.join(re.escape(mot) for mot in _mots_de_niveau()), re.I)

_CLASSE_PAR_NOM = _classes_par_nom()

# Version labels are not translated; experimental versions are never reader-facing
_VERSION_PAR_LIBELLE = {
    GAME_VERSIONS[cle].label.lower(): cle
    for cle in version_keys()
}

# Base stats lines of the export: Points (spent on level up) and Scrolls
_LIGNE_POINTS = re.compile(
    r'^\s*(?:%s)\s*:\s*(\S.*)?$'
    % '|'.join(re.escape(mot) for mot in _mots_traduits(['Points'])), re.I)
_LIGNE_PARCHOS = re.compile(
    r'^\s*(?:%s)\s*:\s*(\S.*)?$'
    % '|'.join(re.escape(mot) for mot in _mots_traduits(['Scrolls'])), re.I)
# The export's build-wide exo options, "Exos: AP 1 / MP 1 / Range 0"
_LIGNE_EXOS = re.compile(
    r'^\s*(?:%s)\s*:\s*(\S.*)?$'
    % '|'.join(re.escape(mot) for mot in _mots_traduits(['Exos'])), re.I)
# "Vitality 101". Use match, not search: search backtracks from every position
_UNE_CARACTERISTIQUE = re.compile(
    r'([A-Za-zÀ-ɏ]+(?: +[A-Za-zÀ-ɏ]+)*)\s+(\d{1,4})')


def _caracteristiques_par_nom():
    """{normalised stat name: internal name}, in the five languages."""
    from django.utils.translation import override
    par_nom = {}
    for nom, _cle in STATS_NAMES:
        par_nom[_ocr_normalize(nom)] = nom
    for langue in LANGUES:
        with override(langue):
            for nom, _cle in STATS_NAMES:
                par_nom.setdefault(_ocr_normalize(localized_stat_name(nom)),
                                   nom)
    return par_nom


_CARACTERISTIQUE_PAR_NOM = _caracteristiques_par_nom()


def _exos_par_nom():
    """{normalised AP, MP or Range word: exo option}, in the five languages."""
    from django.utils.translation import gettext, override
    par_nom = {}
    for langue in LANGUES:
        with override(langue):
            for mot, option in (('AP', 'ap_exo'), ('MP', 'mp_exo'),
                                ('Range', 'range_exo')):
                par_nom.setdefault(_ocr_normalize(gettext(mot)), option)
    return par_nom


_EXO_PAR_NOM = _exos_par_nom()


def _lit_exos(reste):
    """{exo option: piece count} from "AP 1 / MP 1 / Range 0"."""
    trouve = {}
    for morceau in reste.split('/'):
        m = _UNE_CARACTERISTIQUE.match(morceau.strip())
        if not m:
            continue
        option = _EXO_PAR_NOM.get(_ocr_normalize(m.group(1)))
        if option is not None:
            trouve[option] = min(int(m.group(2)), MAX_OBJETS)
    return trouve


def _lit_caracteristiques(reste):
    """{internal name: value} from "Vitality 101 / Strength 50"."""
    trouve = {}
    connus = _CARACTERISTIQUE_PAR_NOM
    for morceau in reste.split('/'):
        m = _UNE_CARACTERISTIQUE.match(morceau.strip())
        if not m:
            continue
        nom = connus.get(_ocr_normalize(m.group(1)))
        if nom is None:
            continue
        trouve[nom] = int(m.group(2))
    return trouve


# Python copy of parseStatLine in the inventory template, keep both in sync
_PLAGE = re.compile(r'\d\s*(?:a|à|to|bis)\s*\d', re.I)
# Groups: sign, number, percent, label
_LIGNE_DE_STAT = re.compile(
    r'^[^0-9+\-]*?(?:([+\-])\s*)?(\d(?:[\d.,]|\s+(?=[\d.,]))*)'
    r'(?:\s*(%))?\s*(.+)$')


def _lit_ligne_de_stat(ligne, lexique):
    """{'key', 'value'}, or None when the line cannot be read."""
    if _PLAGE.search(ligne):
        return None
    m = _LIGNE_DE_STAT.match(ligne)
    if not m:
        return None
    signe = -1 if m.group(1) == '-' else 1
    groupes = [g for g in re.split(r'[\s.,]+', m.group(2).strip()) if g]
    # The stat icon often reads as a digit: "4 50 Force" is 50
    if len(groupes) == 1:
        chiffres = groupes[0]
    elif all(len(g) == 3 for g in groupes[1:]):
        chiffres = ''.join(groupes)
    elif len(groupes) == 2:
        chiffres = groupes[1]
    else:
        return None
    try:
        valeur = signe * int(chiffres)
    except ValueError:
        return None
    if valeur == 0:
        return None
    etiquette = _ocr_normalize(m.group(4))
    if m.group(3) == '%':
        cle = lexique.get('% ' + etiquette) or lexique.get(etiquette)
    else:
        cle = lexique.get(etiquette) or lexique.get('% ' + etiquette)
    return {'key': cle, 'value': valeur} if cle else None


def _langue_du_texte(lignes, structure, langue):
    """Language whose lexicon reads the most lines, the reader's on a tie."""
    lexiques = _ocr_stat_lexicon(structure)
    meilleure = langue if langue in lexiques else 'en'

    def score(code):
        lexique = lexiques.get(code) or {}
        return sum(1 for l in lignes if _lit_ligne_de_stat(l, lexique))

    meilleur = score(meilleure)
    for code in sorted(lexiques):
        if code == meilleure:
            continue
        autre = score(code)
        if autre > meilleur:
            meilleur, meilleure = autre, code
    return meilleure, lexiques.get(meilleure) or {}


def _jets_de_la_piece(structure, item, jets, game_version,
                      lignes_ajoutees=False):
    """(applied {stat id: value}, detail per roll line)."""
    # A stat the item lacks is refused unless exo or lignes_ajoutees (site links)
    portees = dict(item.stats or ())
    appliques = {}
    lignes = []
    for jet in jets:
        stat = structure.get_stat_by_key(jet['key'])
        if stat is None:
            continue
        exo = ((jet['key'] in EXO_STAT_KEYS
                and jet['value'] > portees.get(stat.id, 0))
               or (lignes_ajoutees and stat.id not in portees))
        detail = {'key': jet['key'], 'value': jet['value'],
                  'name': localized_stat_name(stat.name, game_version),
                  'applied': False, 'out_of_range': False, 'exo': exo,
                  'low': None, 'high': None,
                  'too_large': abs(jet['value']) > MAX_STAT_VALUE}
        if detail['too_large'] or (stat.id not in portees and not exo):
            lignes.append(detail)
            continue
        if stat.id not in portees:
            # Pure exo, no catalogue range to check
            detail['applied'] = True
            appliques[stat.id] = jet['value']
            lignes.append(detail)
            continue
        plage = get_stat_range(item, stat.id)
        if plage is not None:
            bas, haut = plage
            detail['low'], detail['high'] = bas, haut
            detail['out_of_range'] = not (bas <= jet['value'] <= haut)
        detail['applied'] = True
        appliques[stat.id] = jet['value']
        lignes.append(detail)
    return appliques, lignes


def _noms_laches(structure, game_version):
    """The word index the loosely typed names are read against."""
    def construit():
        mots_de_type = {}
        types = _search_types(structure, True)
        for type_name in types:
            for mot in _mots_traduits([type_name]):
                liste = mots(mot)
                if len(liste) == 1:
                    mots_de_type.setdefault(liste[0], set()).add(type_name)
        niveau = _search_level(structure)
        entrees = []
        vus = set()
        for type_name in types:
            for item in structure.get_unique_items_by_type_and_level(type_name,
                                                                     niveau):
                if item.id in vus or item.removed:
                    continue
                vus.add(item.id)
                noms = {structure.get_item_name_in_language(item, langue)
                        for langue in LANGUES}
                noms.add(item.name)
                entrees.append((item.id, type_name,
                                [n for n in noms if n and not n.startswith('[!]')]))
        return Noms(entrees, mots_de_type, _noms_des_panoplies(structure),
                    _mots_ordinaires(game_version))
    return noms_de(game_version, structure, construit)


def _noms_des_panoplies(structure):
    return {nom for panoplie in structure.get_sets_list()
            for nom in set(panoplie.localized_names.values()) | {panoplie.name}
            if nom and not nom.startswith('[!]')}


def _en_minuscules(textes):
    """The words written in lowercase, so not the names the texts quote."""
    return {mot for texte in textes
            for mot in mots(' '.join(m for m in texte.split() if m.islower()))}


@lru_cache(maxsize=1)
def _mots_du_site():
    return frozenset(_en_minuscules(
        texte for langue in LANGUES
        for paire in translation(langue)._catalog.items()
        for texte in paire
        if isinstance(texte, str)))


def _mots_ordinaires(game_version):
    """The words of the spells, classes, stats and of the site's own sentences."""
    ordinaires = set(_mots_du_site())
    for texte in itertools.chain(_CLASSE_PAR_NOM, _CARACTERISTIQUE_PAR_NOM):
        ordinaires.update(mots(texte))
    for sorts in get_spell_reference(game_version).values():
        for sort in sorts:
            for nom in sort['name'].values():
                ordinaires.update(mots(nom))
            ordinaires |= _en_minuscules(sort['description'].values())
    return ordinaires


def _panoplies(structure):
    """{normalised set name in any language: set}, names two sets share left out."""
    par_nom = {}
    for panoplie in structure.get_sets_list():
        noms = set(panoplie.localized_names.values()) | {panoplie.name}
        for nom in noms:
            if not nom or nom.startswith('[!]'):
                continue
            par_nom.setdefault(_normalized_text(nom), []).append(panoplie)
    return {nom: liste[0] for nom, liste in par_nom.items()
            if all(p.id == liste[0].id for p in liste)}


class _Lecteur:
    """Turns one line or piece of a line into pool entries."""

    def __init__(self, structure, game_version, pool, index, langue):
        self.structure = structure
        self.game_version = game_version
        self.index = index
        self.langue = langue
        self.par_id = {entree[1].id: entree for entree in pool}
        self.mots_max = max((len(entree[0].split()) for entree in pool), default=0)
        self._noms = None
        self._panoplies = None

    def peut_etre_un_nom(self, texte):
        """False for a tooltip's level line or a line longer than any name, OCR noise."""
        requete = _normalized_text(texte)
        return (len(requete.split()) <= self.mots_max + 2
                and not _entete_infobulle().search(requete))

    def exacte(self, texte):
        requete = _normalized_text(texte)
        nue = _sans_suffixe(requete)
        entree = (_entree_exacte(requete, self.index, self.langue)
                  if len(requete) >= MIN_LIGNE else None)
        if entree is None and nue != requete and len(nue) >= MIN_LIGNE:
            entree = _entree_exacte(nue, self.index, self.langue)
        return entree

    def _panoplie_nommee(self, texte):
        if self._panoplies is None:
            self._panoplies = _panoplies(self.structure)
        return self._panoplies.get(_sans_suffixe(_normalized_text(texte)))

    def nomme_sa_panoplie(self, texte, item_id):
        """True when the line names the set the item belongs to, as a tooltip does under its name."""
        panoplie = self._panoplie_nommee(texte)
        return panoplie is not None and item_id in panoplie.items

    def panoplie(self, texte):
        """The entries of a set named exactly, or []."""
        panoplie = self._panoplie_nommee(texte)
        if panoplie is None:
            return []
        return [self.par_id[item_id] for item_id in panoplie.items
                if item_id in self.par_id]

    def _index_des_mots(self):
        if self._noms is None:
            self._noms = _noms_laches(self.structure, self.game_version)
        return self._noms

    def sans_type(self, texte):
        """(entry or None, True when the line is a name less its type word)."""
        item_id, sans_type = self._index_des_mots().sans_type(
            _sans_suffixe(_normalized_text(texte)))
        return self.par_id.get(item_id), sans_type

    def lache(self, texte):
        return self.par_id.get(
            self._index_des_mots().item(_sans_suffixe(_normalized_text(texte))))

    def un_nom(self, texte):
        """(entry, approximate) for a piece naming one item, or (None, False)."""
        entree = self.exacte(texte)
        if entree is not None:
            return entree, False
        entree, sans_type = self.sans_type(texte)
        if not sans_type:
            entree = self.lache(texte)
        return entree, entree is not None

    def deux_noms(self, texte):
        """[(piece, entry, approximate)] for a piece holding two names, or []."""
        texte = texte.strip()
        if len(texte.split()) > MAX_MOTS_COUPES:
            return []
        paires = []
        for coupure in re.finditer(r'\s+', texte):
            gauche = texte[:coupure.start()].strip()
            droite = texte[coupure.end():].strip()
            if (len(_normalized_text(gauche)) < MIN_LIGNE
                    or len(_normalized_text(droite)) < MIN_LIGNE):
                continue
            a, approche_a = self.un_nom(gauche)
            if a is None:
                continue
            b, approche_b = self.un_nom(droite)
            if b is not None:
                paires.append([(gauche, a, approche_a), (droite, b, approche_b)])
        # Every way to cut the piece must name the same two items
        if len({frozenset(e[1].id for _m, e, _a in p) for p in paires}) != 1:
            return []
        return min(paires, key=lambda p: sum(a for _m, _e, a in p))

    def morceau(self, texte):
        """[(piece, entry, approximate)] a piece of a line names."""
        texte = _PUCE.sub('', texte.strip())
        entrees = self.panoplie(texte)
        if entrees:
            return [(texte, entree, False) for entree in entrees]
        entree, approche = self.un_nom(texte)
        if entree is not None:
            return [(texte, entree, approche)]
        return self.deux_noms(texte)

    def morceaux(self, ligne):
        """([(piece, entry, approximate)], [unread pieces]) for a line of several pieces."""
        morceaux = [m for m in _SEPARATEURS.split(ligne) if m.strip()]
        if len(morceaux) < 2:
            return [], []
        lus, non_lus = [], []
        for morceau in morceaux:
            trouve = self.morceau(morceau)
            if trouve:
                lus.extend(trouve)
            else:
                non_lus.append(morceau.strip())
        return lus, non_lus


_CODE_CADEAU = re.compile(r'[A-Z0-9]{4}(?:[ -]?[A-Z0-9]{4}){3}')


def is_gift_code(text):
    """True when the whole paste is one Ankama gift code."""
    code = text.strip()
    if not _CODE_CADEAU.fullmatch(code):
        return False
    return any(c.isdigit() for c in code) and any(c.isalpha() for c in code)


def read_items(text, game_version, language):
    """Read a build from pasted text."""
    structure = get_structure(game_version)

    item_ids = []
    matched = []
    ignored = []
    vus = set()
    tronque = False

    lignes = [l.strip() for l in (text or '').splitlines()]
    lignes = [l for l in lignes if l]
    if len(lignes) > MAX_LIGNES:
        lignes = lignes[:MAX_LIGNES]
        tronque = True

    # The game language can differ from the site one, guess it from the rolls
    langue_lue, lexique = _langue_du_texte(lignes, structure, language)
    pool, index = _pool(structure, langue_lue)
    lecteur = _Lecteur(structure, game_version, pool, index, langue_lue)

    # Item the next roll lines belong to, until the next item name
    courante = None
    jets_orphelins = 0
    closest_searches = 0

    char_class = None
    char_level = None
    version_lue = None
    points = {}
    parchos = {}
    exos = None

    def _ajoute(entree, ligne, approche):
        """The piece the next roll lines belong to, or None when it is not added."""
        nonlocal tronque
        _plain, item, nom, type_name = entree
        if len(item_ids) >= len(slots_for(game_version)):
            tronque = True
            return None
        # Two Gelanos are two items, only the exact same line is a duplicate
        cle = (item.id, ligne)
        if cle in vus:
            return None
        vus.add(cle)
        item_ids.append(item.id)
        piece = {
            'line': ligne,
            'name': nom,
            'type_name': type_name,
            'level': item.level,
            'classes': tuple(getattr(item, 'classes', ())),
            'approximate': approche,
            'item': item,
            'jets_lus': [],
        }
        matched.append(piece)
        return piece

    for ligne in lignes:
        # Our own export lines first, their numbers look like rolls
        m = _LIGNE_POINTS.match(ligne)
        if m:
            points.update(_lit_caracteristiques(m.group(1) or ''))
            continue
        m = _LIGNE_PARCHOS.match(ligne)
        if m:
            parchos.update(_lit_caracteristiques(m.group(1) or ''))
            continue
        m = _LIGNE_EXOS.match(ligne)
        if m:
            exos = dict(exos or {}, **_lit_exos(m.group(1) or ''))
            continue
        m = _ENTETE.search(ligne)
        if m and char_class is None:
            # Internal class name, the view checks CHARACTER_CLASSES
            char_class = _CLASSE_PAR_NOM.get(m.group(1).lower(), m.group(1))
            char_level = int(m.group(2))
            if m.group(3):
                version_lue = _VERSION_PAR_LIBELLE.get(
                    m.group(3).strip().lower())
            continue

        jet = _lit_ligne_de_stat(ligne, lexique)
        if jet is not None:
            if courante is None:
                jets_orphelins += 1
                ignored.append(ligne)
            else:
                courante['jets_lus'].append(jet)
            continue

        emplacement = _PREFIXE_EMPLACEMENT.match(ligne)
        if emplacement:
            ligne = emplacement.group(2).strip()

        entree = lecteur.exacte(ligne)
        approche = False
        if entree is None:
            if courante is not None and lecteur.nomme_sa_panoplie(ligne, courante['item'].id):
                continue
            if len(_sans_suffixe(_normalized_text(ligne))) < MIN_LIGNE:
                ignored.append(ligne)
                continue
            lus, non_lus = lecteur.morceaux(ligne)
            if not lus:
                lus = [(ligne, e, False) for e in lecteur.panoplie(ligne)]
            if lus:
                for morceau, entree_du_morceau, approche_du_morceau in lus:
                    _ajoute(entree_du_morceau, morceau, approche_du_morceau)
                ignored.extend(non_lus)
                courante = None
                continue
            if (closest_searches >= MAX_CLOSEST_NAME_SEARCHES
                    or not lecteur.peut_etre_un_nom(ligne)):
                ignored.append(ligne)
                continue
            closest_searches += 1
            entree, sans_type = lecteur.sans_type(ligne)
            if not sans_type:
                entree = (_closest_pool_entry(_sans_suffixe(_normalized_text(ligne)), pool)
                          or lecteur.lache(ligne))
            if entree is None and not sans_type:
                deux = lecteur.deux_noms(ligne)
                for morceau, entree_du_morceau, approche_du_morceau in deux:
                    _ajoute(entree_du_morceau, morceau, approche_du_morceau)
                if deux:
                    courante = None
                    continue
            approche = entree is not None
        if entree is None:
            ignored.append(ligne)
            continue
        courante = _ajoute(entree, ligne, approche)

    overrides = {}
    refuses = []
    for piece in matched:
        # Under our export's header a line the piece lacks is a site roll, not an OCR misread
        appliques, detail = _jets_de_la_piece(structure, piece['item'],
                                              piece['jets_lus'], game_version,
                                              lignes_ajoutees=char_class is not None)
        piece['rolls'] = detail
        piece['out_of_range'] = any(d['out_of_range'] for d in detail)
        if appliques:
            overrides[piece['item'].id] = appliques
        for d in detail:
            if not d['applied']:
                refuses.append({'name': piece['name'], 'stat': d['name'],
                                'value': d['value'], 'too_large': d['too_large']})
        del piece['item']
        del piece['jets_lus']

    return {
        'item_ids': item_ids,
        'matched': matched,
        'ignored': ignored,
        'truncated': tronque,
        'game_version': game_version,
        'stat_language': langue_lue,
        'char_class': char_class,
        # Version named in the text header, or None
        'stated_version': version_lue,
        'char_level': char_level,
        'base_points': points,
        'base_scrolled': parchos,
        # {exo option: count} from the export's Exos line, None without one
        'exo_options': exos,
        'overrides': overrides,
        'refused_rolls': refuses,
        'orphan_rolls': jets_orphelins,
    }
