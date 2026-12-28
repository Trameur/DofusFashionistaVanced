# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Read a whole build from pasted text: item names, tooltips and rolls."""

import collections
import copy
import itertools
import re
from functools import lru_cache

from django.utils.translation.trans_real import translation

from chardata.build_import import _can_be_worn_twice
from chardata.fashionista_build import MAX_LEVEL, MAX_STAT_VALUE
from chardata.roll_limits import encyclopedia_ranges, rolls_no_piece_reaches
from chardata.forgemagie_view import (_closest_pool_entry, _normalized_text,
                                      _search_level, _search_types)
from chardata.inventory_view import _ocr_normalize, _ocr_stat_lexicon
from chardata.spell_reference import get_spell_reference
from chardata.stat_range import get_stat_range
from chardata.text_build_dressing import (_AP_MP_RANGE, after_slot_word, is_an_exo_alone, slot_in_brackets,
                                          slots_before, undressed, without_markup, without_notes)
from chardata.text_build_extras import ON_A_PIECE, read as read_an_extra, transcendence_of
from chardata.text_build_loose_names import Noms, mots, noms_de
from chardata.text_build_sheet import characteristics, everywhere, is_a_line_of_totals, label_of
from chardata.text_build_title import heads_a_build, read_title
from chardata.translation_util import (LOCALIZED_CHARACTER_CLASSES,
                                       localized_stat_name)
from chardata.version_compat import class_exists_in_version
from chardata.worn_additions import held_by
from fashionistapulp.dofus_constants import (CHARACTER_CLASSES, SLOTS, STATS_NAMES, TYPE_NAME_TO_SLOT,
                                            TYPE_NAME_TO_SLOT_NUMBER, slots_for)
from fashionistapulp.exo_options import exo_per_item, takes_an_exo
from fashionistapulp.game_versions import GAME_VERSIONS, version_keys
from fashionistapulp.model import Model
from fashionistapulp.structure import fits_the_level, get_structure

# Shorter lines are a substring of too many names
MIN_LIGNE = 5

# A whole line may be a shorter name, such as Axel or Rags
MIN_NOM_SEUL = 3

MAX_LONGUEUR_LIGNE = 2000

MAX_LONGUEUR_NOM = 50

MAX_LIGNES = 300

# Lines that get the slow closest-name search; the rest are reported as ignored
MAX_CLOSEST_NAME_SEARCHES = 40

# Pieces of a text looked up as loosely typed names; the rest must be exact
MAX_LOOSE_NAME_SEARCHES = 250

# Longest piece cut in two to look for two names in it
MAX_MOTS_COUPES = 8

# The slots every version has; read_items caps at slots_for(version)
MAX_OBJETS = len(SLOTS)

# Going over the item's value on these stats is an exo
EXO_STAT_KEYS = Model._EXO_STAT_KEYS


# Languages an item name can come in, tried in this order after the reader's
LANGUES = ('en', 'fr', 'es', 'pt', 'de')


class _NomsExacts(dict):
    """The first match as before, and the other pieces with the same name in this language."""

    def __init__(self):
        super().__init__()
        self.partages = {}

    def ajoute(self, cle, entree):
        premiere = self.setdefault(cle, entree)
        if premiere is not entree:
            self.partages.setdefault(cle, [premiere]).append(entree)


def _pool(structure, language):
    """(fuzzy pool in the reader's language, exact index per language)."""
    # Per language: "robotas" is Bedazzling Boots in one, Roboots in another
    niveau = _search_level(structure)
    vus = set()
    pool = []
    index = {langue: _NomsExacts() for langue in LANGUES + ('_interne',)}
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
                    index[langue].ajoute(cle, entree)
            # Older "Copy as text" exports wrote the internal name
            interne = _normalized_text(item.name)
            if interne:
                index['_interne'].ajoute(interne, entree)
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
_TYPE_PAR_PREFIXE = {mot.lower(): type_name for type_name in TYPE_NAME_TO_SLOT_NUMBER
                     for mot in _mots_traduits([type_name])}
_PREFIXE_EMPLACEMENT = re.compile(
    r'^(%s)\s*:\s*(.+)$' % '|'.join(map(re.escape, _TYPE_PAR_PREFIXE)), re.I)


_SECOND_SLOT = re.compile(r'[^\W\d_]+ ?2 ?:')


def _mots_de_niveau():
    """The header's "lvl" word in the five languages."""
    return _mots_traduits(['lvl'])


# Level written after a name: "(niv. 200)", "Lvl 60", "- nivel 200"
_SUFFIXE_NIVEAU = None

# Set count after a name, "(2/8)"
_SUFFIXE_COMPTE = re.compile(r'\s*[(\[]\s*\d{1,2}\s*/\s*\d{1,2}\s*[)\]]\s*$')

# The comma of "2,5M" separates nothing
_SEPARATEURS = re.compile(r'\s*(?:[;|]|,(?!\d)|(?<!\d),)\s*|\s[/+&\u2022\u00b7\u2192\u2013\u2014-]\s')

_PUCE = re.compile(r'^[-*]+\s*')

# "1x King Ping - Krone", "Set: King Ping - Krone"
MAX_WORDS_BEFORE_A_NAME = 3

# The game's chat writes the pieces a player links as "[Gelano] [Dragodinde]", after the speaker's name
_LIEN_DU_CHAT = re.compile(r'\[((?=[^\[\]]{0,117}[^\W\d_]{3})[^\[\]]{3,120})\]')


def _suffixe_niveau():
    global _SUFFIXE_NIVEAU
    if _SUFFIXE_NIVEAU is None:
        mots = {_normalized_text(mot) for mot in _mots_de_niveau()}
        mots.update(('lvl', 'lv', 'level', 'niv', 'niveau', 'nivel', 'nv', 'stufe'))
        _SUFFIXE_NIVEAU = re.compile(
            r'(?:\s*[-,(\[]\s*|\s+)(?:%s)\.?\s*:?\s*(\d{1,3})(?: #(\d{1,10}))?\s*[)\]]?\s*$'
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
            r'\b(?:%s)\.?\s*(\d{1,3})\s*\+'
            % '|'.join(re.escape(mot) for mot in sorted(mots, key=len, reverse=True)
                       if mot))
    return _ENTETE_INFOBULLE


_NIVEAU_ECRIT = re.compile(
    r'(?:^|\s)[(\[]\s*(\d{1,3})\s*[)\]]|^(?:[(\[]\s*)?(?:lvl|lv|level|niv|niveau|nivel|nv|stufe)\.?\s*(\d{1,3})\b')


def _niveau_de_la_piece(texte):
    requete = _normalized_text(undressed(texte))
    while requete:
        suffixe = _suffixe_niveau().search(requete)
        if suffixe:
            return int(suffixe.group(1)), int(suffixe.group(2)) if suffixe.group(2) else None
        niveau = _NIVEAU_ECRIT.search(requete)
        if niveau:
            return int(niveau.group(1) or niveau.group(2)), None
        nue = without_notes(_SUFFIXE_COMPTE.sub('', requete))
        if nue == requete:
            break
        requete = nue
    return None, None


def _sans_suffixe(requete):
    """The normalised name without a level or set count written after it."""
    while True:
        nue = _SUFFIXE_COMPTE.sub('', _suffixe_niveau().sub('', requete)).strip()
        if nue == requete:
            return nue
        requete = nue


def _nom_nu(texte, notes=None):
    """The normalised name less what is written around it."""
    requete = _normalized_text(undressed(texte))
    while True:
        nue = without_notes(_sans_suffixe(requete), notes)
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


def _lit_entete(ligne):
    """The header match of a line, past a build name that ends like one: "Old - Iop lvl 100 - Cra lvl 200 - Retro"."""
    premier = m = _ENTETE.search(ligne)
    while m:
        libelle = (m.group(3) or '').lower()
        if (m.group(1).lower() in _CLASSE_PAR_NOM
                and (libelle in _VERSION_PAR_LIBELLE
                     or not libelle and premier.group(1).lower() in _CLASSE_PAR_NOM)):
            return m
        m = _ENTETE.search(ligne, m.start() + 1)
    return premier


# The export's build-wide exo options, "Exos: AP 1 / MP 1 / Range 0"
_LIGNE_EXOS = re.compile(
    r'^\s*(?:%s)\s*:\s*(\S.*)?$'
    % '|'.join(re.escape(mot) for mot in _mots_traduits(['Exos'])), re.I)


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

_EXO_PAR_NOM = {mot: stat + '_exo' for mot, stat in _AP_MP_RANGE.items()}


def _lit_exos(reste):
    """({exo option: piece count} from "AP 1 / MP 1 / Range 0", whether each part is read)."""
    lues, tout_lu = characteristics(reste, _EXO_PAR_NOM)
    return {option: min(count, MAX_OBJETS) for option, count in lues.items()}, tout_lu


# Python copy of parseStatLine in the inventory template, keep both in sync
_PLAGE = re.compile(r'\d\s*(?:a|à|to|bis)\s*\d', re.I)
# Groups: sign, number, percent, label
_LIGNE_DE_STAT = re.compile(
    r'^[^0-9+\-]*?(?:([+\-])\s*)?(\d(?:[\d.,]|\s+(?=[\d.,]))*)'
    r'(?:\s*(%))?\s*(.+)$')


def _lit_ligne_de_stat(ligne, lexique):
    """{'key', 'value'}, or None when the line cannot be read."""
    ligne = ligne.replace('\u2212', '-')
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
    if valeur == 0 and not m.group(1):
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


def refuse_extra_exos(structure, item, rolls, lines):
    if len(rolls) < 2 or not exo_per_item(structure.game_version):
        return []
    base = collections.Counter()
    for stat_id, value in item.stats or ():
        base[stat_id] += value
    raised = [stat_id for stat_id, value in rolls.items()
              if structure.get_stat_by_id(stat_id).key in EXO_STAT_KEYS and value > base[stat_id]]
    refused = []
    for stat_id in raised[1:]:
        del rolls[stat_id]
        key = structure.get_stat_by_id(stat_id).key
        for line in lines:
            if line['key'] == key and line['applied']:
                line['applied'] = False
                line['refused_exo'] = True
                refused.append(line)
    return refused


def refused_roll(name, line):
    return {'name': name, 'stat': line['name'], 'value': line['value'],
            'too_large': line['too_large'], 'key': line['key'], 'limit': line['limit'],
            'refused_exo': line.get('refused_exo', False)}


def _jets_de_la_piece(structure, item, jets, game_version,
                      lignes_ajoutees=False):
    """(applied {stat id: value}, detail per roll line)."""
    # A stat the item lacks is refused unless exo or lignes_ajoutees (site links)
    portees = dict(item.stats or ())
    limits = rolls_no_piece_reaches(structure, item, {jet['key']: jet['value'] for jet in jets})
    appliques = {}
    lignes = []
    for jet in jets:
        stat = structure.get_stat_by_key(jet['key'])
        if stat is None or not jet['value'] and stat.id not in portees:
            continue
        malus = portees.get(stat.id, 0)
        if jet['key'] in EXO_STAT_KEYS and malus < 0 and jet['key'] not in limits:
            jet = dict(jet, value=min(jet['value'], malus + 1))
        exo = ((jet['key'] in EXO_STAT_KEYS
                and jet['value'] > portees.get(stat.id, 0)
                and (stat.id in portees or takes_an_exo(structure, item)))
               or (lignes_ajoutees and stat.id not in portees))
        detail = {'key': jet['key'], 'value': jet['value'],
                  'name': localized_stat_name(stat.name, game_version),
                  'applied': False, 'out_of_range': False, 'exo': exo,
                  'low': None, 'high': None,
                  'limit': limits.get(jet['key']) if exo or stat.id in portees else None}
        detail['too_large'] = detail['limit'] is not None or abs(jet['value']) > MAX_STAT_VALUE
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
    refuse_extra_exos(structure, item, appliques, lignes)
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
                    _mots_ordinaires(game_version), _noms_des_panoplies(structure, vus))
    return noms_de(game_version, structure, construit)


def _noms_des_panoplies(structure, portes=None):
    """The set names in every language, only of the sets with a piece in portes when given."""
    return {nom for panoplie in structure.get_sets_list()
            if portes is None or not portes.isdisjoint(panoplie.items)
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


def _title_classes(game_version):
    return {mots(nom)[0]: classe for nom, classe in _CLASSE_PAR_NOM.items()
            if class_exists_in_version(classe, game_version)}


def elements_in_a_name(name, char_class, game_version):
    """The elements read_title reads in the name of a build of that class, or an empty set."""
    if not name or not char_class:
        return set()
    lu = read_title('%s %s' % (name, char_class), _title_classes(game_version),
                    lambda mot: _noms_laches(get_structure(game_version), game_version).porte(mot))
    return lu[3] if lu else set()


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
        self._sans_bords = None
        self._loose_searches = 0

    def peut_etre_un_nom(self, texte):
        """False for a tooltip's level line or a line longer than any name, OCR noise."""
        requete = _normalized_text(texte)
        return (len(requete.split()) <= self.mots_max + 2
                and not _entete_infobulle().search(requete))

    def exacte(self, texte, minimum=MIN_LIGNE):
        requete = _normalized_text(texte)
        entree = (_entree_exacte(requete, self.index, self.langue)
                  if len(requete) >= minimum else None)
        if entree is None:
            nue = _sans_suffixe(requete)
            if nue != requete and len(nue) >= minimum:
                entree = _entree_exacte(nue, self.index, self.langue)
                if entree is not None:
                    return entree
            nue = _nom_nu(texte)
            if nue != requete and len(nue) >= minimum:
                entree = (_entree_exacte(nue, self.index, self.langue)
                          or _entree_exacte(nue, self._index_sans_bords(), self.langue))
        return entree

    def homonymes(self, texte, entree):
        requete = _normalized_text(texte)
        for cle in (requete, _sans_suffixe(requete), _nom_nu(texte)):
            if cle in self.index[self.langue]:
                noms = self.index[self.langue]
                return noms.partages.get(cle) if noms[cle] is entree else None
            for noms in self.index.values():
                if cle in noms.partages and noms[cle] is entree:
                    return noms.partages[cle]
        return None

    def _index_sans_bords(self):
        """The names that start or end with a mark, "Axt Hi'Ohm'", less the marks undressed() takes off."""
        if self._sans_bords is None:
            self._sans_bords = {}
            for langue, noms in self.index.items():
                nus = self._sans_bords[langue] = {}
                for nom, entree in noms.items():
                    if nom and not (nom[0].isalnum() and nom[-1].isalnum()):
                        nu = undressed(nom)
                        autre = nus.get(nu, entree)
                        nus[nu] = entree if autre is not None and autre[1].id == entree[1].id else None
        return self._sans_bords

    def _panoplie_nommee(self, texte):
        if self._panoplies is None:
            self._panoplies = _panoplies(self.structure)
        return self._panoplies.get(_nom_nu(texte))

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

    def sans_type(self, texte, dofus=True):
        """(entry or None, True when the line is a name less its type word); dofus: a Dofus goes first."""
        item_id, sans_type = self._index_des_mots().sans_type(
            _nom_nu(texte), dofus and slot_in_brackets(texte) in (None, 'Dofus'))
        return self.par_id.get(item_id), sans_type

    def is_a_dofus(self, texte):
        """True when the line is the name of a Dofus less that word, "Ocre"."""
        entree = self.sans_type(texte)[0]
        return entree is not None and entree[3] == 'Dofus'

    def types_dits(self, texte):
        """The item types a slot word before a name, or alone, says; an empty set without one."""
        if self.exacte(texte, MIN_NOM_SEUL) is not None:
            return set()
        nu = undressed(texte)
        tete = nu.partition(':')[0]
        return slots_before(nu) or (set() if self.is_a_dofus(tete) else self._index_des_mots().types_nommes(tete))

    def types_au_dessus(self, texte):
        """The item types a line that only says a slot, "Monture :", gives the line under it."""
        nu = undressed(texte)
        return set() if ':' in nu or slots_before(nu) else self.types_dits(nu)

    def deux_couleurs(self, couleur, voisin, entree=None, avant=False):
        """(True when a mount joins the short Dofus name to the piece beside it, the entry of that mount or None)."""
        if entree is not None and entree[3] != 'Pet' or not self.is_a_dofus(couleur):
            return False, None
        joint, item_id = self._index_des_mots().deux_couleurs(
            _nom_nu(couleur), _nom_nu(voisin), entree and entree[1].id, avant)
        return joint, self.par_id.get(item_id)

    def titre(self, texte):
        """What read_title reads in a line that names no item and no set, or None."""
        lu = read_title(texte, _title_classes(self.game_version),
                        lambda mot: self._index_des_mots().porte(mot))
        if (lu is None or self.exacte(texte, MIN_NOM_SEUL) is not None
                or self._panoplie_nommee(texte) is not None or self.sans_type(texte)[0]):
            return None
        return lu

    def names_pieces(self, texte):
        """True when the text is an item name or holds pieces."""
        return self.exacte(texte, MIN_NOM_SEUL) is not None or bool(self.morceaux(texte)[0])

    def ends_with_a_piece(self, ligne, entete):
        """True for "Gelano - Pandawa lvl 7": the class word is an item of that level, after other pieces."""
        entree = self.exacte(entete.group(1), MIN_NOM_SEUL)
        return (entree is not None and entree[1].level == int(entete.group(2))
                and self.names_pieces(ligne[:entete.start()]))

    def lache(self, texte):
        self._loose_searches += 1
        if self._loose_searches > MAX_LOOSE_NAME_SEARCHES:
            return None
        return self.par_id.get(self._index_des_mots().item(_nom_nu(texte)))

    def un_nom(self, texte, dofus=False):
        """(entry, approximate) for a piece naming one item, or (None, False)."""
        entree = self.exacte(texte)
        if entree is not None:
            return entree, False
        entree, sans_type = self.sans_type(texte, dofus)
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

    def morceau(self, texte, dofus=True):
        """[(piece, entry, approximate)] a piece of a line names."""
        texte = _PUCE.sub('', texte.strip())
        entrees = self.panoplie(texte)
        if entrees:
            return [(texte, entree, False) for entree in entrees]
        apres = after_slot_word(undressed(texte)) if self.exacte(texte) is None else None
        if apres is not None:
            texte = apres[1]
        entree, approche = self.un_nom(texte, dofus)
        if entree is not None:
            return [(texte, entree, approche)]
        return self.deux_noms(texte)

    def morceaux(self, ligne, dofus=True):
        """([(piece, entry, approximate)], [unread pieces]) for a line of several pieces.

        dofus: False under a slot word that keeps the short names of the Dofus out.
        """
        morceaux = self._coupes(ligne)
        if len(morceaux) < 2 and (not morceaux or self.exacte(morceaux[0]) is None):
            return [], []
        lus, non_lus = [], []
        avant = None
        for rang, morceau in enumerate(morceaux):
            if avant is not None and avant[0] is None:
                avant = (morceau, avant[1])
                continue
            dits = self.types_dits(morceau)
            if dits:
                dofus = 'Dofus' in dits
            joint, monture = self.deux_couleurs(morceau, *avant) if avant else (False, None)
            if monture is not None:
                avant = ('%s / %s' % (avant[0].strip(), morceau.strip()), monture)
                lus[-1] = avant + (True,)
                continue
            if not lus and rang + 1 < len(morceaux) and self.is_a_dofus(morceau):
                suivant = (self.morceau(morceaux[rang + 1], dofus) or [(None, None, False)])[-1][1]
                joint_apres, monture = self.deux_couleurs(morceau, morceaux[rang + 1], suivant, avant=True)
                joint = joint or joint_apres
                if monture is not None:
                    lus.append(('%s / %s' % (morceau.strip(), morceaux[rang + 1].strip()), monture, True))
                    avant = (None, monture)
                    continue
            trouve = self.morceau(morceau, dofus and not joint)
            avant = (morceau, trouve[-1][1] if trouve else None)
            if trouve:
                lus.extend(trouve)
                if trouve[-1][1][3] == 'Dofus':
                    dofus = True
            elif re.search(r'[^\W\d_]{3}', morceau):
                non_lus.append(morceau.strip())
        return lus, non_lus

    def _coupes(self, ligne):
        """The pieces of a line; a name that holds a separator, "King Ping - Krone", stays whole, less the words before it."""
        coupures = list(_SEPARATEURS.finditer(ligne))
        coupes = []
        debut = None
        for depart, arrivee in zip([0] + [c.end() for c in coupures],
                                   [c.start() for c in coupures] + [len(ligne)]):
            if not ligne[depart:arrivee].strip():
                continue
            entier = None
            if debut is not None:
                departs = [debut + mot.start() for mot in re.finditer(r'\S+', ligne[debut:fin])]
                entier = next((ligne[d:arrivee] for d in departs[:MAX_WORDS_BEFORE_A_NAME + 1]
                               if _SEPARATEURS.search(_nom_nu(ligne[d:arrivee]))
                               and self.exacte(ligne[d:arrivee], MIN_NOM_SEUL)), None)
            if entier is None:
                coupes.append(ligne[depart:arrivee])
                debut, fin = depart, arrivee
            else:
                coupes[-1] = entier
                debut = None
        return coupes


_CODE_CADEAU = re.compile(r'[A-Z0-9]{4}(?:[ -]?[A-Z0-9]{4}){3}')


def is_gift_code(text):
    """True when the whole paste is one Ankama gift code."""
    code = text.strip()
    if not _CODE_CADEAU.fullmatch(code):
        return False
    return any(c.isdigit() for c in code) and any(c.isalpha() for c in code)


def _liens_du_chat(ligne):
    """[(name, how many times the line gave it before)] of a line of chat links, the line alone otherwise."""
    liens = list(_LIEN_DU_CHAT.finditer(ligne))
    if not liens:
        return [(ligne, 0)]
    avant = ligne[:liens[0].start()].strip()
    if (avant and (len(liens) < 2 or not avant.endswith(':'))
            or _LIEN_DU_CHAT.sub('', ligne[liens[0].start():]).strip(' ,;|/+-.')):
        return [(ligne, 0)]
    noms = [lien.group(1).strip() for lien in liens]
    return [(nom, noms[:rang].count(nom)) for rang, nom in enumerate(noms)]


def _proof_sentences():
    """The sentences on the search that a copied build ends with, in the five languages."""
    phrases = _mots_traduits([
        'Proven optimum. The solver checked that no other legal combination scores higher on '
        'your criteria.',
        'Proven optimum among sets without a negative %% resistance: the solver checked that none '
        'of them scores higher on your criteria.',
        'Quick search: the solver stopped as soon as it knew this set is within %(gap)s%% of the '
        'best one without a negative %% resistance on your criteria. A better set may exist, so '
        'this is not a proof.',
        'Quick search: the solver stopped as soon as it knew this set is within %(gap)s%% of the '
        'best on your criteria. A better set may exist, so this is not a proof.',
        'Best set found in %(limit)s seconds. The solver ran out of time before it could prove '
        'that nothing beats it, so this is the best it reached, not a proof.'])
    return re.compile('(?:%s)$' % '|'.join(
        re.escape(' '.join((phrase % {'gap': 0, 'limit': 0} if '%' in phrase else phrase).split()))
        .replace('0', r'[\d.,]{1,9}') for phrase in phrases))


_PROOF_SENTENCE = _proof_sentences()
_HOME_LINE = re.compile(r'https?://(?:www\.)?dofusfashionista\.gg/?$')


def _names_of_the_totals():
    from django.utils.translation import override
    names = set()
    for language in LANGUES:
        with override(language):
            names.update(_ocr_normalize(localized_stat_name(name, version))
                         for name in ('AP', 'MP', 'Range', 'Vitality', 'Power')
                         for version in version_keys())
    return names


_TOTALS = _names_of_the_totals()


def _one_rune_a_line(ligne, lecteur):
    """The line cut before each piece that follows the rune of another, "Hat | TRA +4 Water Damage | Boots"."""
    lignes = [[]]
    rune = False
    for part in ligne.split('|'):
        if rune and lecteur.morceau(part.strip()):
            lignes.append([])
            rune = False
        elif any(lignes[-1]) and (transcendence_of(part.strip(), lecteur.game_version) or (None, None))[1]:
            rune = True
        lignes[-1].append(part.strip())
    return [' | '.join(parts) for parts in lignes] if len(lignes) > 1 else [ligne]


def _notes_after_a_piece(ligne, lecteur):
    """(the line with "| Exo MP" as "(Exo MP)", (transcendence rune id, its text) or None, [unread notes])."""
    parts = [part.strip() for part in ligne.split('|')]
    kept, unread = [], []
    with_an_exo = set()
    piece = 0
    rune = None
    for part in parts:
        found = transcendence_of(part, lecteur.game_version) if kept else None
        if found is not None:
            if found[1] is None or rune is not None:
                unread.append(part)
            else:
                rune = found[1], part
        elif kept and is_an_exo_alone(part):
            if piece not in with_an_exo:
                with_an_exo.add(piece)
                kept[piece] += ' (%s)' % part.strip(' ()[]')
            elif part not in kept[piece]:
                unread.append(part)
        elif part:
            kept.append(part)
            if len(kept) > 1 and lecteur.morceau(part):
                piece = len(kept) - 1
    if not (with_an_exo or rune or unread):
        return ligne, None, []
    return ' | '.join(kept), rune, unread


def _is_a_line_of_a_copied_build(line):
    """True for the totals, the proof and the address a copied build carries beside its pieces."""
    if _HOME_LINE.match(line) or _PROOF_SENTENCE.match(line):
        return True
    totals = [part.rpartition(' ') for part in line.split(' / ')]
    return all(value.lstrip('-').isdigit() and _ocr_normalize(name) in _TOTALS
               for name, _space, value in totals)


# Slots filled again after a gap that make the rest another build
MIN_SLOTS_FILLED_AGAIN = 3

# Pieces above a title without a colon that make it the heading of another build
MIN_PIECES_BEFORE_A_TITLE = 3


def _room(game_version):
    """{slot less its number: how many pieces it holds}."""
    return collections.Counter(re.sub(r'\d+$', '', slot) for slot in slots_for(game_version))


def _too_many(slots, item_ids, game_version):
    """The indexes to drop so the pieces fit the build, the last ones of the slots already full."""
    room = _room(game_version)
    worn = collections.Counter()
    beyond = []
    rings = {item_id for slot, item_id in zip(slots, item_ids) if slot == 'ring'}
    for index, slot in enumerate(slots):
        if slot == 'ring' and len(rings) > 1 and item_ids[index] in item_ids[:index]:
            beyond.append(index)
            continue
        worn[slot] += 1
        if worn[slot] > room[slot]:
            beyond.append(index)
    extra = len(slots) - sum(room.values())
    return beyond[-extra:] if extra > 0 else []


def _start_of_a_second_build(pieces, game_version):
    """The index of the first piece of a second build in [(slot, block, heading number)], or None."""
    room = _room(game_version)
    worn = collections.Counter()
    start = None
    for index, (slot, block, heading) in enumerate(pieces):
        if index and block != pieces[index - 1][1]:
            start = index
        worn[slot] += 1
        if worn[slot] > room[slot]:
            break
    else:
        return None
    under = next(index for index, piece in enumerate(pieces) if piece[2] == heading)
    if under and _filled_again(pieces, under, room):
        return under
    if start is None:
        return None
    return start if _filled_again(pieces, start, room) >= MIN_SLOTS_FILLED_AGAIN else None


def _filled_again(pieces, start, room):
    """How many slots with room for one piece are filled both before and after start."""
    before = {slot for slot, _block, _heading in pieces[:start] if room[slot] == 1}
    return len(before.intersection(slot for slot, _block, _heading in pieces[start:]))


def _starts_another_piece(ligne, types, type_name):
    """True for a line like "Hat: ???" that says a slot and names something, under a piece it cannot be about."""
    nu = undressed(ligne)
    reste = ligne.partition(':')[2].strip() or slots_before(nu) and after_slot_word(nu)[1]
    if not types or not reste:
        return False
    if type_name not in types:
        return True
    return TYPE_NAME_TO_SLOT_NUMBER[type_name] > 1 and bool(
        _suffixe_niveau().sub('', ' ' + _normalized_text(reste)).strip())


def _accord_des_jets(structure, item, jets):
    plages = encyclopedia_ranges(structure, item)
    naturels = presents = 0
    for jet in jets:
        if jet['key'] in plages:
            presents += 1
            bas, haut = plages[jet['key']]
            if bas <= jet['value'] <= haut:
                naturels += 1
    return naturels, presents


def _departage(structure, candidats, texte, types, suite, lexique, niveau):
    """Narrow a shared name only on evidence, keeping catalogue order on a tie."""
    type_dit = slot_in_brackets(texte)
    if type_dit:
        types = {type_dit}
    candidats = [c for c in candidats if c[3] in types] or candidats
    if len(candidats) == 1:
        return candidats[0], False
    ecrit, numero = _niveau_de_la_piece(texte)
    notes = []
    _nom_nu(texte, notes)
    jets = [{'key': cle, 'value': 1} for cle, exo in notes if not exo]
    for ligne, _deja, _bloc, _numero in suite:
        jet = _lit_ligne_de_stat(ligne, lexique)
        if jet:
            jets.append(jet)
            continue
        nue = _normalized_text(ligne)
        detail = _entete_infobulle().match(nue) or _suffixe_niveau().fullmatch(' ' + nue)
        if not detail:
            break
        ecrit = ecrit or int(detail.group(1))
    if ecrit is not None:
        candidats = [c for c in candidats if c[1].level == ecrit] or candidats
    if numero is not None:
        candidats = [c for c in candidats if c[1].id == numero] or candidats
    if jets and len(candidats) > 1:
        scores = [_accord_des_jets(structure, c[1], jets) for c in candidats]
        meilleur = max(scores)
        candidats = [c for c, score in zip(candidats, scores) if score == meilleur]
    if niveau and len(candidats) > 1:
        candidats = [c for c in candidats if fits_the_level(c[1], niveau)] or candidats
    return candidats[0], len(candidats) > 1


def read_items(text, game_version, language):
    """Read a build from pasted text."""
    structure = get_structure(game_version)

    item_ids = []
    matched = []
    ignored = []
    vus = set()
    tronque = False

    lignes = [without_markup(' '.join(l.split())[:MAX_LONGUEUR_LIGNE]) for l in (text or '').splitlines()]
    numerotees = []
    bloc = 0
    for numero, l in enumerate(lignes):
        if not l:
            bloc = numero + 1
        numerotees.extend((lien, deja, bloc, numero) for lien, deja in _liens_du_chat(l) if l)
    if len(numerotees) > MAX_LIGNES:
        numerotees = numerotees[:MAX_LIGNES]
        tronque = True
    lignes = [l for l, _deja, _bloc, _numero in numerotees]

    # The game language can differ from the site one, guess it from the rolls
    langue_lue, lexique = _langue_du_texte(lignes, structure, language)
    pool, index = _pool(structure, langue_lue)
    lecteur = _Lecteur(structure, game_version, pool, index, langue_lue)
    numerotees = [(partie, deja, bloc, numero) for ligne, deja, bloc, numero in numerotees
                  for partie in (_one_rune_a_line(ligne, lecteur) if '|' in ligne else [ligne])]

    # Item the next roll lines belong to, until the next item name
    courante = None
    jets_orphelins = 0
    closest_searches = 0

    char_class = None
    char_level = None
    titre = None
    version_lue = None
    points = {}
    parchos = {}
    exos = None
    second_line = None
    places = []
    nom_lu = None
    autour = {'weapon_forge': {}}
    lignes_autour = []

    def _ajoute(entree, ligne, approche, deja, autre_place=False):
        """The piece the next roll lines belong to, or None when it is not added."""
        nonlocal tronque
        if len(item_ids) >= 2 * len(slots_for(game_version)):
            tronque = True
            return None
        ambigu = False
        candidats = None if approche else lecteur.homonymes(ligne, entree)
        if candidats:
            entree, ambigu = _departage(
                structure, candidats, ligne, dits or section, numerotees[position + 1:],
                lexique, char_level or (titre[1] if titre else None))
        _plain, item, nom, type_name = entree
        if autre_place and not deja:
            deja = _copies(entree)
        # Two Gelanos are two items, only the exact same line under the same heading is a duplicate
        cle = (item.id, ligne, deja, noms_de_build)
        if cle in vus:
            return None
        vus.add(cle)
        item_ids.append(item.id)
        places.append((TYPE_NAME_TO_SLOT[type_name], (bloc, titres), noms_de_build))
        piece = {
            'line': ligne,
            'name': nom,
            'type_name': type_name,
            'level': item.level,
            'classes': tuple(getattr(item, 'classes', ())),
            'approximate': approche,
            'ambiguous': ambigu,
            'item': item,
            'jets_lus': [],
            'extras': {},
        }
        matched.append(piece)
        return piece

    titres = 0
    noms_de_build = 0
    au_dessus = {}
    blocs = {}

    def avant(position):
        piece = (len(matched) - 1, len(courante['jets_lus']), courante['extras']) if courante else None
        return copy.deepcopy((position, points, parchos, exos, autour, lignes_autour, ignored,
                              jets_orphelins, char_class, char_level, nom_lu, version_lue, piece))

    ligne_avant = tenue = None
    rune = None
    pieces_avant = 0

    def _copies(entree):
        """1 for the second "Ring: Gelano" of our own export or a "Ring 2: Gelano", when the ring can be worn twice."""
        _plain, item, _nom, type_name = entree
        return int(item_ids.count(item.id) == 1
                   and _can_be_worn_twice(structure, item, type_name, game_version))

    def _pose_la_rune():
        """Give the rune written after the last piece of a line to that piece."""
        if rune is not None and len(matched) > pieces_avant:
            matched[-1]['extras']['transcendence'] = rune
        elif rune is not None:
            ignored.append(rune[1])

    section = set()
    for position, (ligne, deja, bloc, numero) in enumerate(numerotees):
        _pose_la_rune()
        rune = None
        if (bloc, titres) not in blocs:
            blocs[bloc, titres] = avant(bloc)
        if '|' in ligne:
            ligne, rune, non_lues = _notes_after_a_piece(ligne, lecteur)
            pieces_avant = len(matched)
            ignored.extend(non_lues)
        types_de_la_ligne = lecteur.types_dits(ligne)
        autre_piece = courante is not None and _starts_another_piece(
            ligne, types_de_la_ligne, courante['type_name'])
        dits = types_de_la_ligne or (lecteur.types_au_dessus(ligne_avant) if ligne_avant else set())
        if ligne.endswith(':') or (types_de_la_ligne and ':' not in ligne):
            section = lecteur.types_au_dessus(ligne)
        elif types_de_la_ligne or (position and bloc != numerotees[position - 1][2]):
            section = set()
        dofus = not dits or 'Dofus' in dits
        if not dits and tenue is not None and lecteur.deux_couleurs(ligne, tenue)[0]:
            dofus = False
        tenue = ligne if not dofus and lecteur.is_a_dofus(ligne) else None
        ligne_avant = ligne
        if ligne.endswith(':'):
            titres += 1
            blocs[bloc, titres] = avant(numero + 1)
        if (heads_a_build(ligne, _CLASSE_PAR_NOM) if ligne.endswith(':') else
                len(item_ids) >= MIN_PIECES_BEFORE_A_TITLE and not _lit_entete(ligne)
                and lecteur.titre(ligne) is not None):
            noms_de_build += 1
            au_dessus[noms_de_build] = avant(numero + 1)
        # Our own export lines first, their numbers look like rolls
        m = _lit_entete(ligne)
        if (m and (char_class is not None or titre is not None) and item_ids
                and m.group(1).lower() in _CLASSE_PAR_NOM):
            second_line = numero + 1
            break
        fiche = label_of(ligne)
        if fiche is not None:
            quoi, reste = fiche
            partout = everywhere(reste) if quoi == 'scrolls' else None
            if partout is not None:
                parchos.update((nom, partout) for nom, _cle in STATS_NAMES)
            elif quoi != 'best turn':
                lues, tout_lu = characteristics(reste, _CARACTERISTIQUE_PAR_NOM)
                (points if quoi == 'points' else parchos).update(lues)
                if not tout_lu:
                    ignored.append(ligne)
            continue
        m = _LIGNE_EXOS.match(ligne)
        if m:
            lues, tout_lu = _lit_exos(m.group(1) or '')
            exos = dict(exos or {}, **lues)
            limit = MAX_OBJETS if exo_per_item(game_version) else 1
            if not tout_lu or any(count > limit for count in lues.values()):
                ignored.append(ligne)
            continue
        autre = read_an_extra(ligne, game_version, courante and courante['item'],
                              char_class is not None)
        if autre is not None:
            quoi, valeur = autre
            if quoi in ON_A_PIECE:
                if courante is None or valeur is None:
                    ignored.append(ligne)
                else:
                    courante['extras'][quoi] = (valeur, ligne)
                continue
            if quoi == 'weapon_forge':
                autour[quoi].update([valeur])
            else:
                autour[quoi] = valeur
            lignes_autour.append(ligne)
            continue
        m = _lit_entete(ligne)
        if (titre is None and char_class is None and not item_ids
                and not (m and m.group(1).lower() in _CLASSE_PAR_NOM)):
            titre = lecteur.titre(ligne)
            if titre is not None:
                if not titre[2]:
                    ignored.append(ligne)
                continue
        # "- Gelano lvl 60" and "Gobball Headgear - Gelano lvl 60" are pieces, not a header
        if m and char_class is None and not lecteur.ends_with_a_piece(ligne, m) and (
                m.group(1).lower() in _CLASSE_PAR_NOM
                or lecteur.exacte(ligne, MIN_NOM_SEUL) is None and not lecteur.morceaux(ligne)[0]):
            # Internal class name, the view checks CHARACTER_CLASSES
            char_class = _CLASSE_PAR_NOM.get(m.group(1).lower(), m.group(1))
            char_level = int(m.group(2))
            if not 1 <= char_level <= MAX_LEVEL:
                char_level = None
            if char_level is None or not m.group(3) and lecteur.names_pieces(ligne[:m.start()]):
                ignored.append(ligne)
            nom_ecrit = ligne[:m.start()].strip()
            if char_class in CHARACTER_CLASSES and nom_ecrit.lower() not in _CLASSE_PAR_NOM:
                nom_lu = nom_ecrit[:MAX_LONGUEUR_NOM] or None
            if m.group(3):
                version_lue = _VERSION_PAR_LIBELLE.get(
                    m.group(3).strip().lower())
            continue

        if char_class is not None and _is_a_line_of_a_copied_build(ligne):
            continue
        if ((titre is not None or not item_ids) and is_a_line_of_totals(ligne, _TOTALS)
                or not item_ids and is_a_line_of_totals(ligne, lexique)):
            continue

        emplacement = _PREFIXE_EMPLACEMENT.match(ligne)
        nom = emplacement.group(2).strip() if emplacement else ligne
        entree = lecteur.exacte(nom, MIN_NOM_SEUL)
        jet = _lit_ligne_de_stat(ligne, lexique)
        if (jet is not None and entree is None
                and not ('|' in ligne and lecteur.morceau(ligne.partition('|')[0]))):
            if courante is None:
                jets_orphelins += 1
                ignored.append(ligne)
            else:
                courante['jets_lus'].append(jet)
            continue

        autre_place = emplacement and char_class is not None or _SECOND_SLOT.match(ligne)
        type_dit = None
        if emplacement:
            dits = {_TYPE_PAR_PREFIXE.get(emplacement.group(1).lower())}
            ligne = nom
        if entree is None and not emplacement:
            apres = after_slot_word(undressed(ligne))
            if apres is not None:
                type_dit, ligne = apres
                entree = lecteur.exacte(ligne, MIN_NOM_SEUL)
        approche = False
        if entree is None:
            if courante is not None and lecteur.nomme_sa_panoplie(ligne, courante['item'].id):
                continue
            if autre_piece:
                courante = None
            if len(_nom_nu(ligne)) < MIN_LIGNE and not (dofus and lecteur.is_a_dofus(ligne)):
                ignored.append(ligne)
                continue
            lus, non_lus = lecteur.morceaux(ligne, dofus)
            if not lus:
                lus = [(ligne, e, False) for e in lecteur.panoplie(ligne)]
            if lus:
                for morceau, entree_du_morceau, approche_du_morceau in lus:
                    _ajoute(entree_du_morceau, morceau, approche_du_morceau, deja)
                ignored.extend(non_lus)
                courante = None
                continue
            if (closest_searches >= MAX_CLOSEST_NAME_SEARCHES
                    or not lecteur.peut_etre_un_nom(ligne)):
                ignored.append(ligne)
                continue
            closest_searches += 1
            entree, sans_type = lecteur.sans_type(ligne, dofus)
            if not sans_type:
                entree = (_closest_pool_entry(_nom_nu(ligne), pool)
                          or lecteur.lache(ligne))
            if entree is None and not sans_type:
                deux = lecteur.deux_noms(ligne)
                for morceau, entree_du_morceau, approche_du_morceau in deux:
                    _ajoute(entree_du_morceau, morceau, approche_du_morceau, deja)
                if deux:
                    courante = None
                    continue
            approche = entree is not None
            if (approche and type_dit
                    and TYPE_NAME_TO_SLOT[entree[3]] != TYPE_NAME_TO_SLOT[type_dit]):
                entree = None
        if entree is None:
            ignored.append(ligne)
            continue
        courante = _ajoute(entree, ligne, approche, deja, autre_place)

    _pose_la_rune()
    debut = _start_of_a_second_build(places, game_version)
    if debut is not None:
        _slot, bloc_du_second, titre_du_second = places[debut]
        if titre_du_second != places[debut - 1][2]:
            before = au_dessus[titre_du_second]
        else:
            before = blocs[bloc_du_second]
        (second_line, points, parchos, exos, autour, lignes_autour, ignored,
         jets_orphelins, char_class, char_level, nom_lu, version_lue, piece) = before
        if piece is not None:
            index_piece, count, extras = piece
            del matched[index_piece]['jets_lus'][count:]
            matched[index_piece]['extras'] = extras
        del item_ids[debut:], matched[debut:]
    left_out = []
    slots = [slot for slot, _bloc, _titre in places[:len(item_ids)]]
    for rang in reversed(_too_many(slots, item_ids, game_version)):
        left_out.insert(0, matched.pop(rang)['name'])
        del item_ids[rang]

    classe_du_titre, niveau_du_titre = titre[:2] if titre and char_class is None else (None, None)
    elements = elements_in_a_name(nom_lu, char_class, game_version)
    if not elements and titre and char_class in (None, titre[0]):
        elements = titre[3]
    overrides = {}
    first_rolls = {}
    refuses = []
    posees = {'dracorunes': [], 'transcendences': [], 'placed_exos': []}
    per_piece = exo_per_item(game_version)
    for piece in matched:
        notes = []
        _nom_nu(piece['line'], notes)
        porte = False
        if per_piece:
            notes.reverse()
        for note in notes:
            if any(jet['key'] == note[0] for jet in piece['jets_lus']):
                continue
            stat = structure.get_stat_by_key(note[0])
            line = dict(structure.get_item_by_id(piece['item'].id).stats or ()).get(stat.id)
            its_own = line is not None and line >= 0
            if not its_own and not porte and takes_an_exo(structure, piece['item']):
                jet = {'key': note[0], 'value': (line or 0) + 1}
                if per_piece:
                    piece['jets_lus'].insert(0, jet)
                else:
                    piece['jets_lus'].append(jet)
                porte = True
            elif note[1] or not its_own:
                ignored.append(piece['line'])
                break
        # Under our export's header a line the piece lacks is a site roll, not an OCR misread
        appliques, detail = _jets_de_la_piece(structure, piece['item'],
                                              piece['jets_lus'], game_version,
                                              lignes_ajoutees=char_class is not None)
        item_id = piece['item'].id
        if item_id not in first_rolls:
            first_rolls[item_id] = detail
            if appliques:
                overrides[item_id] = appliques
        elif appliques != overrides.get(item_id, {}):
            piece['different_rolls'] = True
        piece['rolls'] = first_rolls[item_id]
        piece['out_of_range'] = any(d['out_of_range'] for d in piece['rolls'])
        lues = piece.pop('extras')
        gardees, refusees = held_by(
            game_version, piece['item'], {quoi: valeur for quoi, (valeur, _ligne) in lues.items()},
            {d['key']: d['value'] for d in piece['rolls'] if d['applied']},
            {cle for _item_id, cle in posees['placed_exos']})
        for quoi, cle in (('dracorune', 'dracorunes'), ('transcendence', 'transcendences'),
                          ('exo', 'placed_exos')):
            if quoi in gardees:
                posees[cle].append((piece['item'].id, gardees[quoi]))
                lignes_autour.append('%s: %s' % (piece['name'], lues[quoi][1]))
        ignored.extend(lues[quoi][1] for quoi in refusees)
        for d in detail:
            if not d['applied']:
                refuses.append(refused_roll(piece['name'], d))
        del piece['item']
        del piece['jets_lus']

    return {
        'item_ids': item_ids,
        'matched': matched,
        'ignored': ignored,
        'truncated': tronque or bool(left_out),
        'lines_cut': tronque,
        # Names of the pieces past the slots of the build
        'left_out': left_out,
        # The text went on with another build, left out
        'second_build': second_line is not None,
        'second_line': second_line,
        'game_version': game_version,
        'stat_language': langue_lue,
        'char_class': char_class or classe_du_titre,
        # Version named in the text header, or None
        'stated_version': version_lue,
        'char_level': char_level or niveau_du_titre,
        'base_points': points,
        'base_scrolled': parchos,
        # {exo option: count} from the export's Exos line, None without one
        'exo_options': exos,
        # Name in our export's header, None without one
        'name': nom_lu,
        # Elements its title or that name says, an empty set without one
        'elements': elements,
        'gender': autour.get('gender'),
        'temporix': autour.get('temporix', False),
        'weapon_forge': autour['weapon_forge'],
        'dracorunes': posees['dracorunes'],
        'transcendences': posees['transcendences'],
        'placed_exos': posees['placed_exos'],
        'lines_beside': lignes_autour,
        'overrides': overrides,
        'refused_rolls': refuses,
        'orphan_rolls': jets_orphelins,
    }
