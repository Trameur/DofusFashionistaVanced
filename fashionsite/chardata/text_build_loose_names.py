# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Item names typed loosely: words in another order, a letter off, a type word."""

import collections
import re

from chardata.forgemagie_view import _normalized_text
from chardata.text_build_dressing import slot_of

_MOT = re.compile(r'[^\W_]+')

# Short words a reader leaves out or adds: "de", "of", "pa"
MOT_COURT = 3

# Words a line may hold past the longest name and still name one item
MOTS_EN_PLUS = 2

# Item names of one type that make a word theirs, though a spell holds it: "ivory", a colour of mounts
MIN_NOMS_D_UN_TYPE = 20

# Words a kind of mount stands beside, "Muldo Ivoire", "Muldo Ocre"; a colour stands beside the few kinds
MIN_COULEURS = 10

DIMINUTIFS = ('ita', 'ito', 'illa', 'illo', 'ica', 'ico', 'inha', 'inho')

_CACHE = {}


def mots(texte):
    """The normalised words of a name or a line."""
    return _MOT.findall(_normalized_text(texte))


def _longs(texte):
    """The long words of a name, in order."""
    liste = mots(texte) if isinstance(texte, str) else texte
    return [mot for mot in liste if len(mot) > MOT_COURT and not mot.isdigit()]


def _une_lettre(court, long_):
    """True when long_ is court with one letter added or changed."""
    if len(long_) - len(court) not in (0, 1):
        return False
    i = 0
    while i < len(court) and court[i] == long_[i]:
        i += 1
    if len(court) == len(long_):
        return court[i + 1:] == long_[i + 1:]
    return court[i:] == long_[i + 1:]


def _deux_lettres_echangees(a, b):
    """True when the words differ by two neighbours swapped: "mjaor", "major"."""
    if len(a) != len(b):
        return False
    ecarts = [i for i in range(len(a)) if a[i] != b[i]]
    return (len(ecarts) == 2 and ecarts[1] == ecarts[0] + 1
            and a[ecarts[0]] == b[ecarts[1]] and a[ecarts[1]] == b[ecarts[0]])


def _diminutif(base, mot):
    """True when mot is base with a diminutive ending: "vara", "varita"."""
    if len(base) < 4 or base[-1] not in 'aeo':
        return False
    racine = base[:-1]
    return any(mot == racine + fin for fin in DIMINUTIFS)


def proches(a, b):
    """Two words that name the same thing in a typed item name."""
    if a == b:
        return True
    court, long_ = sorted((a, b), key=len)
    if len(long_) < 4 or long_.isdigit() or court.isdigit():
        return False
    if _une_lettre(court, long_) or _deux_lettres_echangees(court, long_):
        return True
    if len(court) >= 4 and long_.startswith(court) and len(long_) - len(court) <= 2:
        return True
    return _diminutif(court, long_) or _diminutif(long_, court)


def _cles(mot):
    """The keys two near words share: the word less one letter, or its start."""
    cles = {mot}
    cles.update(mot[:i] + mot[i + 1:] for i in range(len(mot)))
    cles.update(('<', mot[:len(mot) - n]) for n in (0, 1, 2) if len(mot) - n >= 4)
    return cles


class Noms:
    """Every item name of a version in every language, by word.

    entrees: (item id, type name, [names]); mots_de_type: {word: {type names}};
    panoplies: the set names; portables: those with a piece in entrees;
    ordinaires: the words that alone never name an item.
    """

    def __init__(self, entrees, mots_de_type, panoplies=(), ordinaires=(), portables=()):
        self.panoplies = [set(mots(nom)) for nom in panoplies]
        self.panoplies_nues = self._sans_mot_de_panoplie([set(mots(nom)) for nom in portables])
        self.ordinaires = set(ordinaires)
        self.noms = []
        self._genres = None
        self._couleurs = None
        self.par_mot = {}
        self.mots_de_type = mots_de_type
        for item_id, type_name, noms in entrees:
            for nom in noms:
                liste = mots(nom)
                if not liste:
                    continue
                numero = len(self.noms)
                self.noms.append((item_id, type_name, liste))
                for mot in set(liste):
                    self.par_mot.setdefault(mot, set()).add(numero)
        self.mots_max = max((len(liste) for _id, _type, liste in self.noms), default=0) + MOTS_EN_PLUS
        self.voisins = {}
        for mot in self.par_mot:
            for cle in _cles(mot):
                self.voisins.setdefault(cle, set()).add(mot)

    def porte(self, mot):
        """True when an item or set name of the version holds the word."""
        return mot in self.par_mot or any(mot in panoplie for panoplie in self.panoplies)

    @staticmethod
    def _sans_mot_de_panoplie(panoplies):
        """The long words of each set name, less those that one name in ten holds, "panoplie", "conjunto"."""
        compte = collections.Counter(mot for panoplie in panoplies for mot in panoplie)
        return [{mot for mot in panoplie if len(mot) > MOT_COURT and compte[mot] * 10 <= len(panoplies)}
                for panoplie in panoplies]

    def _equivalents(self, mot):
        """The words of the names that a typed word can stand for."""
        candidats = set()
        for cle in _cles(mot):
            candidats |= self.voisins.get(cle, set())
        for fin in DIMINUTIFS:
            if mot.endswith(fin):
                candidats.update(mot[:-len(fin)] + v for v in 'aeo')
            candidats.add(mot[:-1] + fin)
        return {autre for autre in candidats
                if autre in self.par_mot and (proches(mot, autre) or (
                    len(autre) <= MOT_COURT and _une_lettre(*sorted((mot, autre), key=len))))}

    def _couvre(self, ligne, nom, type_name, equivalents):
        """(rank, enough to name it), or None if a long name word lacks its line word."""

        def de_type(mot):
            return type_name in self.mots_de_type.get(mot, ())

        def cherche(i, libres):
            # (rank, rank tie-break, then long words spelt the same, read by spelling, read)
            if i == len(nom):
                if all(len(m) <= MOT_COURT or de_type(m) for m in libres):
                    # A single letter left out costs nothing: "glourdorak's", "l'ours"
                    return (-sum(1 for m in libres if len(m) > 1), 0, 0, 0, 0)
                return None
            cible = nom[i]
            longue = len(cible) > MOT_COURT
            meilleur = None
            if not longue:
                suite = cherche(i + 1, libres)
                if suite is not None:
                    meilleur = (suite[0] - (len(cible) > 1),) + suite[1:]
            for j, mot in enumerate(libres):
                if mot in libres[:j]:
                    continue
                if mot == cible:
                    gain = (1, 1, 1, 1, 1)
                elif cible in equivalents[mot]:
                    gain = (1, 0, 0, 1, 1)
                elif longue and de_type(mot):
                    gain = (0, 0, 0, 0, 1)
                else:
                    continue
                if not longue:
                    gain = gain[:2] + (0, 0, 0)
                suite = cherche(i + 1, libres[:j] + libres[j + 1:])
                if suite is None:
                    continue
                total = tuple(x + y for x, y in zip(suite, gain))
                if meilleur is None or total > meilleur:
                    meilleur = total
            return meilleur

        longs = [m for m in nom if len(m) > MOT_COURT]
        if len(longs) > sum(1 for m in ligne if de_type(m) or not equivalents[m].isdisjoint(longs)):
            return None
        resultat = cherche(0, list(ligne))
        if resultat is None:
            return None
        egaux, epeles, lus = resultat[2:]
        if sum(1 for m in nom if len(m) > MOT_COURT) == 1 and lus == 1:
            # A one-word name next to short words: "gelano pa/pm"
            ok = egaux == 1
        else:
            ok = epeles >= 1 and lus >= 2
        return resultat[:2], ok

    def item(self, ligne):
        """The one item id a loosely typed line names, or None."""
        liste = mots(ligne)
        if sum(1 for m in liste if len(m) > 1) < 2 or len(liste) > self.mots_max:
            return None
        longs = [m for m in liste if len(m) > MOT_COURT and not m.isdigit()]
        equivalents = {mot: self._equivalents(mot) for mot in set(liste)}
        numeros = {mot: set().union(*(self.par_mot[autre] for autre in equivalents[mot])) for mot in longs}
        a_lire = [numeros[mot] for mot in longs if mot not in self.mots_de_type]
        # The name holds every long word of the line but its type word
        candidats = (set.intersection(*a_lire) if a_lire
                     else min(numeros.values(), key=len, default=None))
        if not candidats:
            return None
        scores = {}
        lus = set()
        for numero in candidats:
            item_id, type_name, nom = self.noms[numero]
            resultat = self._couvre(liste, nom, type_name, equivalents)
            if resultat is None:
                continue
            score, ok = resultat
            scores[item_id] = max(score, scores.get(item_id, score))
            if ok:
                lus.add(item_id)
        if not lus:
            return None
        meilleur = max(scores.values())
        gagnants = [i for i, score in scores.items() if score == meilleur]
        if len(gagnants) == 1 and gagnants[0] in lus:
            return gagnants[0]
        return None

    def sans_type(self, ligne, dofus_d_abord=True):
        """(item id or None, True when the line is the whole rest of a name less its type word).

        dofus_d_abord: a Dofus wins over the other items that hold the line.
        """
        liste = mots(ligne)
        longs = {m for m in liste if len(m) > MOT_COURT and not m.isdigit()}
        if not longs.difference(self.mots_de_type):
            return None, False
        numeros = set.intersection(*(self.par_mot.get(m, set()) for m in liste))
        if not any(self._est_le_reste(liste, numero) for numero in numeros):
            return None, False
        if dofus_d_abord:
            dofus = self._dofus(liste, longs, numeros)
            if dofus is not None:
                return dofus, True
        trouves = {self.noms[numero][0] for numero in numeros}
        if (len(trouves) > 1 or longs <= self.ordinaires
                or any(longs <= panoplie for panoplie in self.panoplies)):
            return None, True
        return trouves.pop(), True

    def _dofus(self, liste, longs, numeros):
        """The Dofus whose name less "Dofus" is the line, the first of those that share a full name, or None."""
        restes = [n for n in numeros if self.noms[n][1] == 'Dofus' and self._est_le_reste(liste, n)]
        if (not restes or longs in self.panoplies_nues
                or all(mot in self.ordinaires and not self._mot_d_objets(mot) for mot in longs)):
            return None
        par_dofus = {}
        for n in restes:
            par_dofus.setdefault(self.noms[n][0], set()).add(tuple(self.noms[n][2]))
        premier = self.noms[min(restes)][0]
        return None if any(noms.isdisjoint(par_dofus[premier]) for noms in par_dofus.values()) else premier

    def _mot_d_objets(self, mot):
        """True when many items of one type hold the word."""
        types = dict(self.noms[n][:2] for n in self.par_mot.get(mot, ()))
        return max(collections.Counter(types.values()).values(), default=0) >= MIN_NOMS_D_UN_TYPE

    def _genres_de_monture(self):
        """The words that name a kind of mount: they stand with one more word in many names, "Muldo Ivoire"."""
        if self._genres is None:
            autres = {}
            for _id, type_name, nom in self.noms:
                longs = set(_longs(nom))
                if type_name == 'Pet' and len(longs) == 2:
                    for mot in longs:
                        autres.setdefault(mot, set()).update(longs - {mot})
            self._genres = {mot for mot, liste in autres.items() if len(liste) >= MIN_COULEURS} - self.ordinaires
        return self._genres

    def types_nommes(self, ligne):
        """The item types a line made only of slot words names, "Monture", "Mes Dofus", "Muldo", or an empty set."""
        types = set()
        for mot in mots(ligne):
            type_name = slot_of(mot)
            if type_name:
                types.add(type_name)
            elif mot in self.mots_de_type:
                types |= self.mots_de_type[mot]
            elif len(mot) > MOT_COURT and not mot.isdigit():
                if mot not in self._genres_de_monture():
                    return set()
                types.add('Pet')
        return types

    def _couleurs_des_dofus(self):
        """{word: the words that name the same Dofus in every language}, "purpur" with "crimson"."""
        if self._couleurs is None:
            par_dofus = {}
            for item_id, type_name, nom in self.noms:
                longs = _longs(m for m in nom if type_name not in self.mots_de_type.get(m, ()))
                if type_name == 'Dofus' and len(longs) == 1 and len(longs) < len(_longs(nom)):
                    par_dofus.setdefault(item_id, set()).update(longs)
            self._couleurs = {}
            for memes in par_dofus.values():
                for mot in memes:
                    self._couleurs.setdefault(mot, set()).update(memes)
        return self._couleurs

    def deux_couleurs(self, couleur, voisin, item_id=None, avant=False):
        """(True when a mount joins the colour to those of the piece beside it, the id of that mount or None).

        item_id: the mount the piece beside names, if read; avant: the colour is written first, "Ivory / Crimson Dragoturkey".
        """
        ecrits = _longs(couleur)
        if len(ecrits) != 1:
            return False, None
        memes = self._couleurs_des_dofus().get(ecrits[0], set(ecrits))
        if item_id is None and not memes.isdisjoint(_longs(voisin)):
            return False, None
        joint = False
        for mot in ecrits if avant else sorted(memes, key=lambda m: (m != ecrits[0], m)):
            trouve, monture = self._deux_couleurs([mot], voisin, item_id, avant)
            if monture is not None:
                return True, monture
            joint = joint or trouve
        return joint, None

    def _deux_couleurs(self, longs, voisin, item_id, avant):
        numeros = self.par_mot.get(longs[0], ())
        montures = [(self.noms[n][0], _longs(self.noms[n][2])) for n in numeros if self.noms[n][1] == 'Pet']
        noms = [nom for _id, nom in montures]
        if avant:
            montures = [(i, nom) for i, nom in montures
                        if nom[-1] in self._genres_de_monture() or {nom[-1]}.union(longs) in map(set, noms)]
        if item_id is None:
            voisins = [_longs(voisin)]
        else:
            voisins = [_longs(nom) for i, _type, nom in self.noms if i == item_id]
        mots_de_monture = set().union(*noms)
        joint = False
        trouves = set()
        for autres in voisins:
            if set(longs) <= set(autres):
                return False, None
            # Touch has a "Dragoperu Marfim e Marfim": a name with one word twice does not tell its colours
            if len(set(autres)) < len(autres):
                continue
            couleurs = []
            genre = item_id is None
            for mot in autres:
                voisines = set().union(*(self._couleurs_des_dofus().get(p, {p}) for p in self._equivalents(mot) | {mot}))
                voisines &= mots_de_monture
                # "Dragodinde" with the colour is a whole mount: the word is its kind, not a second colour
                if any({p}.union(longs) == set(nom) for p in voisines for nom in noms):
                    genre = True
                elif voisines:
                    couleurs.append(voisines)
                    genre = genre or not voisines.isdisjoint(self._genres_de_monture())
            if genre and couleurs and any(all(p.intersection(nom) for p in couleurs) for _id, nom in montures):
                joint = True
            trouves.update(i for i, nom in montures if set(nom) == set(autres).union(longs))
        return joint or bool(trouves), trouves.pop() if item_id is not None and len(trouves) == 1 else None

    def _est_le_reste(self, liste, numero):
        _item_id, type_name, nom = self.noms[numero]
        reste = [m for m in nom if type_name not in self.mots_de_type.get(m, ())]
        debut = next((i for i, m in enumerate(reste) if len(m) > MOT_COURT), 0)
        return len(reste) < len(nom) and any(liste == reste[i:] for i in range(debut + 1))


def noms_de(cle, structure, construit):
    """The word index of a version, built once per loaded structure."""
    garde = _CACHE.get(cle)
    if garde is None or garde[0] is not structure:
        garde = (structure, construit())
        _CACHE[cle] = garde
    return garde[1]
