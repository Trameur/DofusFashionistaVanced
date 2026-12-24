# Copyright (C) 2026 The Dofus Fashionista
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

"""Best damage turn of a Wakfu class, from the spell tables of items_wakfu.db.

    book = SpellBook()
    turn = best_turn(book.spells(class_id, level), role, totals)
"""

import collections
import math
import re
import sqlite3

from . import (wakfu_aura, wakfu_client_spells, wakfu_defense, wakfu_family, wakfu_recipient,
               wakfu_sublimations, wakfu_value)
from .wakfu_stats import OUT_OF_COMBAT_CAPS
from .wakfu_value_rules import RULES

# The tables hold the French figures and the French level-245 text
TEXT_LANGUAGE = 'fr'
TEXT_LEVEL = 245

DAMAGE_ELEMENTS = wakfu_value.ELEMENTS + ('light',)

ENEMY = 'enemy'
EVENT = 'event'
OTHERWISE = 'otherwise'
BERSERK = 'berserk'
PICTURED = 'pictured target'
OBJECT = 'object target'
STILL = 'stood still'
GAUGE = 'class gauge'
STATE = 'class state'
# What a spell gives beside its hits, which no turn adds
GAIN, BONUS, HEAL_BONUS = 'gain', 'bonus', 'heal bonus'
# The target stands in the class's aura, the Bellaphone's Bellaura
AURA = 'aura'
SKIPPED = 'row'
UNREAD = 'unread criterion'
GAP = 'client gap'
RECIPIENTS = ('caster', 'allies')
MAY_REACH_CASTER = 'may also reach the caster: the area turns with the cast direction'
# "no portal" holds while the role does not take "portal"
NOT = 'no '

DEFAULT_CONDITIONS = frozenset((ENEMY,))

LABELS = {
    ENEMY: 'cast on an enemy',
    EVENT: 'lands on a later event, never on the cast',
    OTHERWISE: 'the other branch of the condition before it',
    BERSERK: 'caster under Berserk',
    AURA: 'the target stands in the Bellaura',
    PICTURED: 'cast on a target the text only pictures',
    OBJECT: 'cast on an object',
    STILL: 'the caster has not moved this turn',
    GAUGE: 'class gauge',
    STATE: 'class state',
    SKIPPED: 'damage row not counted',
    UNREAD: 'a criterion function the family turn does not read',
    GAP: 'the client spell table does not explain the encyclopedia figures',
    GAIN: 'gives AP or WP',
    BONUS: 'a damage or critical bonus',
    HEAL_BONUS: 'a heal or critical bonus',
    'damage bonus': 'percent damage bonus',
    'repeat': 'repeats or doubles its effects',
    'next cast': 'changes a later cast',
    'carrying': 'the Pandawa carries a target',
    'dragon form': 'dragon form',
    'bounce': 'bounces to another enemy',
    'summon target': 'the target is a summon',
    'precise shot': 'precise shot, spends Precision',
    'portal': 'a portal is involved',
    'turret': 'a turret is on the field',
    'serein': 'Serein stance',
    'exalte': 'Exalte stance',
    'fourbe': 'Fourbe mode',
    'fuyard': 'Fuyard mode',
    'enutrof form': 'Enutrof form',
    'phorzerker form': 'Phorzerker form',
}

# The character is always in exactly one of these
STANCES = (('serein', 'exalte'), ('fourbe', 'fuyard'),
           ('enutrof form', 'phorzerker form'))

FIGURE = re.compile(r"\b(Dommages?|Soins?)(\s+supplémentaires)?\s*:\s*(-?\d+)"
                    r"(?!\d|[.,]\d)")
SEPARATOR = re.compile(r"(\s*:\s*-(?!\d)\s*|\s*:\s*|\s+-\s+|^\s*-\s+)")
SECTION = re.compile(r"\b(?:Effets\s+si\s+(\w+)|Effets\s+normaux)\b")
STARTER = re.compile(
    r"(?:^|(?<=\s))(Si|Sinon|Sur|Par|Tous|Lancé|En|Au|À|Lorsqu|Quand|Forme|Tir"
    r"|Serein|Exalté|Fourbe|Fuyard|Deux|Chaque|Rebond)\b")
COST_CHANGE = re.compile(r"co[uû]te\s+(\d+)\s+(PA|PW|PM)\s+(supplémentaires?|de moins)",
                         re.I)
RESOURCE = {'PA': 'ap', 'PW': 'wp', 'PM': 'mp'}
ALWAYS_REACH = re.compile(r"(?<!:\s)Les dommages sont toujours (mêlée|distance)")
ROW_MELEE = re.compile(r"^\s*\((?:dommages\s+)?mêlée\)")
ADDS = re.compile(r"^\s*(?:supplémentaires?\b|\(sur l'Armure\))")
INSTEAD = re.compile(r"^\s*(?:\([^)]*\)\s*)?à la place\b")
ON_SUMMONS = re.compile(r"^\s*sur (?:les )?invocations\b")
EACH_CAST = re.compile(r"\bà chaque fois que ce sort est lancé[^:]*", re.I)
INFLICTS = re.compile(r"\binflige(?:nt)?\s*$")

EVENT_WORDS = re.compile(
    r"\b(?:en début|en fin|au début|à la mort|lorsqu|quand|en subissant"
    r"|au prochain|meurt|déclenchement|au lancer du sort|à chaque perte"
    r"|en appliquant|en déplaçant|après)", re.I)
AREA_WORDS = re.compile(r"^en$|\b(?:en zone|en ligne|en cercle|sur le chemin)\b",
                        re.I)
TWICE_WORDS = re.compile(r"^deux fois$", re.I)
ENEMY_WORDS = re.compile(
    r"(?:lancé sur (?:un |l')?ennemi|lancé sur (?:une )?cible|sur une autre cible)$",
    re.I)
PICTURED_WORDS = re.compile(r"(?:^|\s)lancé sur$", re.I)
OBJECT_WORDS = re.compile(r"lancé sur (?:le|la|les|le cadran|tourelle)$|^sur graine",
                          re.I)
OTHERWISE_WORDS = re.compile(r"^sinon$", re.I)
STILL_WORDS = re.compile(r"n'a pas utilisé de PM pour se déplacer", re.I)
NEGATION = re.compile(r"\b(?:aucune?|pas|sans|jamais)\b|\bn'|\bne\b", re.I)
NAMED = (
    ('carrying', re.compile(r"\ble pandawa porte\b", re.I)),
    ('dragon form', re.compile(r"\bforme draconique\b", re.I)),
    ('enutrof form', re.compile(r"\bforme enutrof\b", re.I)),
    ('phorzerker form', re.compile(r"\bforme phorzerker\b", re.I)),
    ('serein', re.compile(r"\bserein\b", re.I)),
    ('exalte', re.compile(r"\bexalté\b", re.I)),
    ('fourbe', re.compile(r"\bfourbe\b", re.I)),
    ('fuyard', re.compile(r"\bfuyard\b", re.I)),
    ('bounce', re.compile(r"rebond|^\d+(?:er|e|ème)$", re.I)),
    ('precise shot', re.compile(r"\btir précis\b", re.I)),
    ('summon target', re.compile(r"\binvocation", re.I)),
    ('portal', re.compile(r"\bportail", re.I)),
    (AURA, re.compile(r"\bBellaura\b", re.I)),
)
# The object is a picture the text drops: "Doit cibler un", "Doit cibler une ou un Arbre"
REQUIREMENTS = (
    (OBJECT, re.compile(r"\bDoit cibler (?:un|une)(?:\s+ou\s+(?:un|une))?(?=\s+[A-Z]|\s*$)")),
    ('portal', re.compile(r"\bNe peut être lancé que sur un Portail", re.I)),
    ('turret', re.compile(r"\bLa tourelle doit être sur le terrain", re.I)),
)
MECHANICS = (
    ('repeat', re.compile(r"\bRépète\b|\brépliqué|\beffets(?: du sort)? sont doublés"
                          r"|\bdommages sont propagés", re.I)),
    ('next cast', re.compile(r"\b(?:le|la) prochaine?\b", re.I)),
    ('damage bonus', re.compile(
        r"(?<![-\d.,])\d+(?:[.,]\d+)?\s*%\s*(?:à\s+\d+\s*%\s*)?"
        r"(?:(?:de\s+)?(?:dommages?\s+)?supp|dommages infligés)"
        r"|\(\+\d+\s*%|%\s*des dommages du sort", re.I)),
)
LINE = re.compile(r'\n|\s+-\s+|^-\s+')
GIVES = (
    (GAIN, re.compile(r"(?<![-\d.,])\d+\s*(?:PA|PW)\b|\bcoût (?:du sort est remboursé|en PA)"),
     re.compile(r"co[uû]te|consomme|tous les|\bAllié\b", re.I)),
    (BONUS, re.compile(r"(?<![-\d.,])\d+\s*%\s*(?:Dommages infligés|Coup critique)"
                       r"|(?<!\d)-\s?\d+\s*Résistance élémentaire"),
     re.compile(r"\bvole\b|vol de vie|convertis|invocation|porteur|à la mort|soigne"
                r"|\bAllié\b(?<!Lanceur Allié)", re.I)),
    (HEAL_BONUS, re.compile(r"(?<![-\d.,])\d+\s*%\s*(?:Soins réalisés|Coup critique)"),
     re.compile(r"\bvole\b|invocation|porteur|\bAllié\b(?<!Lanceur Allié)", re.I)),
)
GAUGES = (
    ('Concentration', re.compile(r"\bConcentration\b")),
    ('Point Faible', re.compile(r"\bPoint Faible\b")),
    ('Précision', re.compile(r"\bPrécision\b")),
    ('Retour de flamme', re.compile(r"\bRetour de flamme\b")),
    ('BQ', re.compile(r"\bBQ\b")),
    ('runes', re.compile(r"\b[Rr]unes?\b")),
    ('Charge de Rouage', re.compile(r"\bCharge de Rouage\b")),
    ('Veine', re.compile(r"\bVeine\b")),
    ('Propagateur', re.compile(r"\bPropagateur\b")),
    ('Engrainé', re.compile(r"\bEngrainé\b")),
    ('Pulsar', re.compile(r"\bPulsar\b")),
    ('Traqueur', re.compile(r"\bTraqueur\b")),
    ('Surpression', re.compile(r"\bSurpression\b")),
    ('PS', re.compile(r"\bPS\b")),
)
STATES = (
    ('Berserk', re.compile(r"\bBerserk\b")),
    ('Bouclier', re.compile(r"\b[Bb]oucliers?\b")),
    ('Trésors', re.compile(r"\bTrésors\b")),
    ('Hémorragie', re.compile(r"\bHémorragie\b")),
    ('heure courante', re.compile(r"\b[Hh]eure courante\b")),
    ('Courroux', re.compile(r"\bCourroux\b")),
    ('Égaré', re.compile(r"\bÉgaré\b")),
    ('Imbibé', re.compile(r"\bImbibé\b")),
    ('Ivre', re.compile(r"\bIvre\b")),
    ('Dynamite', re.compile(r"\bDynamite\b")),
    ('Retour de dague', re.compile(r"\bRetours? de dague\b")),
    ('Proie', re.compile(r"\bProie\b")),
    ('Don Céleste', re.compile(r"\bDon Céleste\b")),
    ('Cœur de Lumière', re.compile(r"\bC(?:œ|oe)ur de Lumière\b")),
    ('Lignée', re.compile(r"\bLignée \w+")),
    ('Charge draconique', re.compile(r"\b[Cc]harges? [Dd]raconiques?\b")),
)

#: {the client's name of a class resource: the one of GAUGES its texts give}
RESOURCE_GAUGES = {'huppermage_resource': 'BQ', 'sp': 'PS'}

# Where a row's figures come from
CLIENT = 'client'
HARVEST = 'harvest'
# The client action that runs the effects of its group; a row under any other action is
# the branch of a mechanism this model does not read
GROUP_ACTION = wakfu_family.GROUP_ACTION

# A client criterion that holds when a state is held, not the one that says it is absent
HELD_STATE = re.compile(r"(?<!not )HasState(?:FromUser)?\(")
# A client criterion on the AP, MP or WP the caster has left
POINTS_LEFT = re.compile(r'\bGetCharac\("(?:AP|MP|WP)"\)')
# The client action that gives a figure and a share of it per point of a stat
PER_POINT = 913

# A turn at 0 damage, in percent of value
NO_DAMAGE = -1000.0


class Row(collections.namedtuple(
        'Row', 'position element base critical critical_read conditions unless '
               'mode hits reach heading cost value_read area',
        defaults=(HARVEST, False))):
    """One damage row of a spell at one level.

    conditions: keys that must all hold; unless: keys that cancel the row.
    mode: 'hit' lands with the spell, 'adds' on top, 'instead' replaces the hits.
    value_read: 'client' when base comes from the client spell table, 'harvest' when
    the encyclopedia holds the only curve; critical_read: 'client', 'given',
    'encyclopedia' or 'x<multiplier>'. area: the row hits more than one cell.
    """


class Spell(collections.namedtuple(
        'Spell', 'id name branch ap wp mp low high rows skipped read mechanics unlock gap',
        defaults=(1, None))):
    """A castable spell; skipped: (position, reason) of rows no turn counts.

    mechanics: (key, French text) of what the text says about damage beyond its rows.
    unlock: the level it is castable from; gap: why the client table leaves the
    encyclopedia figures unexplained, or None.
    """


def rule(name):
    return RULES[name].value


def _range(text):
    numbers = [int(n) for n in re.findall(r'\d+', text or '')]
    return (numbers[0], numbers[-1]) if numbers else (0, 0)


def _clean(heading):
    return re.sub(r'\s+', ' ', heading or '').strip(' -')


def _trim(heading):
    heading = _clean(heading)
    starts = [found.start() for found in STARTER.finditer(heading)]
    return heading[starts[-1]:] if starts else heading


def classify(heading):
    """(condition keys, hits) of a heading, trimmed to its last clause; an area is none."""
    text = _trim(heading)
    if not text or AREA_WORDS.search(text) and not EVENT_WORDS.search(text):
        return frozenset(), 1
    if EVENT_WORDS.search(text):
        return frozenset((EVENT,)), 1
    if TWICE_WORDS.search(text):
        return frozenset(), 2
    for key, pattern in ((OTHERWISE, OTHERWISE_WORDS), (ENEMY, ENEMY_WORDS),
                         (OBJECT, OBJECT_WORDS), (PICTURED, PICTURED_WORDS),
                         (STILL, STILL_WORDS)):
        if pattern.search(text):
            return frozenset((key,)), 1
    keys = frozenset(key for key, pattern in NAMED if pattern.search(text))
    if NEGATION.search(text):
        keys = frozenset(NOT + key for key in keys) if len(keys) == 1 else frozenset()
    return keys or frozenset(('if: ' + text.lower(),)), 1


def _headings(before):
    """Headings a figure sits under, innermost first; None when it starts its own line.

    An empty list means the figure continues the list of the figure before it.
    """
    parts = SEPARATOR.split(before)
    texts, seps = parts[0::2], parts[1::2]
    last = len(texts) - 1
    tail = texts[last]
    if tail.strip() and not INFLICTS.search(tail):
        return None
    if not seps:
        return [] if INFLICTS.search(tail) else None

    def kind(sep):
        if ':' in sep:
            return 'list' if '-' in sep else 'colon'
        return 'dash'

    def starts_a_line(text):
        # "Stabilisé (1 tour) Lancé sur ennemi": an item, then a heading of its own
        return _trim(text) != _clean(text)

    found = []
    if not tail.strip() and kind(seps[last - 1]) != 'dash':
        position = last - 1
        found.append(texts[position])
    else:
        position = last
    in_item = position == last
    while position > 0 and not (found and starts_a_line(found[-1])):
        if not in_item:
            if kind(seps[position - 1]) in ('colon', 'list'):
                position -= 1
                found.append(texts[position])
                continue
            in_item = True
        opener = None
        for index in range(position - 1, -1, -1):
            if kind(seps[index]) == 'list':
                opener = index
                break
        if opener is None:
            break
        position = opener
        found.append(texts[position])
        in_item = False
    return [text for text in found if text.strip()]


def _cost_change(text):
    change = collections.Counter()
    for amount, resource, direction in COST_CHANGE.findall(text or ''):
        sign = -1 if 'moins' in direction else 1
        change[RESOURCE[resource.upper()]] += sign * int(amount)
    return change


def read_clauses(normal, critical=None):
    """One entry per damage or healing figure of the level-245 text, in text order.

    (kind, value, critical value or None, conditions, unless, mode, hits, reach,
    heading, cost change)
    """
    normal = normal or ''
    figures = list(FIGURE.finditer(normal))
    critical_values = [int(found.group(3)) for found in FIGURE.finditer(critical or '')]
    if len(critical_values) != len(figures):
        critical_values = [None] * len(figures)
    always = ALWAYS_REACH.search(normal)
    spell_reach = None
    if always:
        spell_reach = 'melee' if always.group(1) == 'mêlée' else 'distance'

    unconditional = []
    out = []
    previous = (frozenset(), 1, '')
    previous_conditional = frozenset()
    for index, found in enumerate(figures):
        start = figures[index - 1].end() if index else 0
        before = normal[start:found.start()]
        stop = figures[index + 1].start() if index + 1 < len(figures) else len(normal)
        after = SEPARATOR.split(normal[found.end():stop])[0]

        headings = _headings(before)
        hits, heading_text = 1, ''
        if headings is None:
            keys = frozenset()
        elif not headings:
            keys, hits, heading_text = previous
        else:
            heading_text = _trim(headings[0])
            collected = set()
            for heading in headings:
                more, many = classify(heading)
                collected |= more
                hits = max(hits, many)
            keys = frozenset(collected)
        previous = (keys, hits, heading_text)

        # "Dommage : 181 en fin de tour de la cible"
        tail = after.strip()
        if tail[:1].islower() and EVENT_WORDS.match(tail):
            keys = keys | {EVENT}
            cut = STARTER.search(tail, 1)
            heading_text = heading_text or (tail[:cut.start()].strip() if cut else tail)

        cost = None
        sections = list(SECTION.finditer(normal, 0, found.start()))
        if sections and sections[-1].group(1):
            state = sections[-1].group(1).lower()
            keys = keys | {BERSERK if state == 'berserk' else 'if: effets si ' + state}
            cost = _cost_change(normal[sections[-1].end():found.start()])

        unless = frozenset()
        if OTHERWISE in keys:
            unless = previous_conditional
            keys = keys - {OTHERWISE}
        if ON_SUMMONS.search(after):
            keys = keys | {'summon target'}
        ramp = EACH_CAST.search(after)
        if ramp:
            keys = keys | {'if: ' + _clean(ramp.group(0)).lower()}

        if found.group(2) or ADDS.search(after):
            mode = 'adds'
        elif INSTEAD.search(after):
            mode = 'instead'
        else:
            mode = None

        reach = spell_reach
        if ROW_MELEE.search(after):
            reach = 'melee'

        if cost is None:
            cost = _cost_change(before) if keys - DEFAULT_CONDITIONS \
                else collections.Counter()
        kind = 'damage' if found.group(1).startswith('Dommage') else 'healing'
        out.append([kind, int(found.group(3)), critical_values[index], keys,
                    unless, mode, hits, reach, heading_text, cost])
        if kind == 'damage' and not keys and not unless:
            unconditional.append(index)
        if keys - DEFAULT_CONDITIONS:
            previous_conditional = keys

    for entry in out:
        keys, unless, mode = entry[3], entry[4], entry[5]
        conditional = bool(keys - DEFAULT_CONDITIONS) or bool(unless)
        if mode is None:
            if not conditional or unless:
                entry[5] = 'hit'
            else:
                replaced = any(other[0] == entry[0] and not other[3] and not other[4]
                               for other in out)
                entry[5] = 'instead' if replaced and not _on_its_own(keys) else 'adds'
        if PICTURED in keys and not unconditional:
            entry[3] = (keys - {PICTURED}) | {ENEMY}
    return [tuple(entry) for entry in out]


def _on_its_own(keys):
    """Whether a clause is a hit of its own: a later event, a bounce, a collision."""
    return EVENT in keys or 'bounce' in keys or any('collision' in key for key in keys)


def _align(rows, clauses):
    """{row position: clause index}, rows and figures matched in order; None if one is missing."""
    matched = {}
    at = 0
    for position, kind, value in rows:
        while at < len(clauses) and (clauses[at][0], clauses[at][1]) != (kind, value):
            at += 1
        if at == len(clauses):
            return None
        matched[position] = at
        at += 1
    return matched


def requirements(normal):
    return frozenset(key for key, pattern in REQUIREMENTS if pattern.search(normal or ''))


def mechanics(normal):
    """(key, French text) of each damage mechanic of the text no figure carries, gauges last."""
    found = []
    for part in SEPARATOR.split(FIGURE.sub(' - ', normal or ''))[0::2]:
        for key, pattern in MECHANICS:
            match = pattern.search(part)
            if match:
                cut = STARTER.search(part, match.end())
                found.append((key, _clean(part[:cut.start()] if cut else part)))
                break
    found.extend((GAUGE, name) for name, pattern in GAUGES if pattern.search(normal or ''))
    return tuple(found)


def gives(shown):
    """The keys of GIVES a spell's text holds, from its lines as the client breaks them."""
    lines = [line for line in LINE.split(shown or '') if line.strip()]
    return tuple(key for key, pattern, other in GIVES
                 if any(pattern.search(line) and not other.search(line) for line in lines))


class SpellBook:
    """Damage spells of the Wakfu classes, from items_wakfu.db.

    The figures of a row come from the client spell table when it holds a curve equal to
    the encyclopedia's at all 245 levels; the text structure (conditions, mode, hits)
    stays on the encyclopedia. critical: optional {(spell id, level): [critical value of
    each damage row]} for the rows the client table does not explain, used below level
    245.
    """

    def __init__(self, db_path=None, critical=None):
        if db_path is None:
            from .fashionista_config import get_items_db_path
            db_path = get_items_db_path('wakfu')
        self.path = db_path
        self.conn = sqlite3.connect('file:%s?mode=ro' % db_path, uri=True)
        self.critical = critical or {}
        self._clauses = {}
        self._mechanics = {}
        self._carriers = {}
        self._client = False
        self._status = {}
        self._recipients = {}
        self._harvest_ids = None
        self._auras = {}

    def close(self):
        self.conn.close()
        if self._client:
            self._client.close()

    def client(self):
        """The client spell reader, or None when the database holds no client spell table."""
        if self._client is False:
            try:
                found = self.conn.execute('SELECT COUNT(*) FROM client_spells').fetchone()[0]
            except sqlite3.OperationalError:
                found = 0
            self._client = wakfu_client_spells.ClientSpellBook(self.path) if found else None
        return self._client

    def client_spell(self, spell_id):
        client = self.client()
        if client is None:
            return None
        try:
            return client.spell(spell_id)
        except KeyError:
            return None

    def aura(self, class_id):
        """The class's wakfu_aura.Aura, or None; read once."""
        if class_id not in self._auras:
            self._auras[class_id] = wakfu_aura.class_aura(self.conn, class_id)
        return self._auras[class_id]

    def recipients(self, spell_id):
        """{client effect id: wakfu_recipient.Recipient} of a spell, read once."""
        if spell_id not in self._recipients:
            self._recipients[spell_id] = wakfu_recipient.recipients_of(self.conn, spell_id)
        return self._recipients[spell_id]

    def client_status(self, spell_id):
        """(status, {position: Match}) of the harvest damage rows against the client spell."""
        if spell_id not in self._status:
            status, matches = wakfu_client_spells.spell_status(self.client(), spell_id)
            self._status[spell_id] = (status, {match.position: match for match in matches})
        return self._status[spell_id]

    def clauses(self, spell_id):
        """(clauses of the level-245 text, {row position: clause index} or None, requirements)."""
        if spell_id not in self._clauses:
            text = self.conn.execute(
                'SELECT normal, critical FROM spell_text WHERE spell = ? AND language = ?',
                (spell_id, TEXT_LANGUAGE)).fetchone() or ('', '')
            clauses = read_clauses(*text)
            rows = self.conn.execute(
                'SELECT position, kind, value FROM spell_effects WHERE spell = ? AND level = ?'
                ' ORDER BY position', (spell_id, TEXT_LEVEL)).fetchall()
            self._clauses[spell_id] = (clauses, _align(rows, clauses),
                                       requirements(text[0]))
            self._mechanics[spell_id] = mechanics(text[0])
        return self._clauses[spell_id]

    def _client_only(self, class_id):
        """Client spells of the class the encyclopedia holds no damage figure for."""
        client = self.client()
        if client is None:
            return ()
        if self._harvest_ids is None:
            self._harvest_ids = set(wakfu_client_spells.harvest_spells(self.conn))
        return tuple(spell for spell in client.class_spells(class_id)
                     if spell.id not in self._harvest_ids)

    def names(self, class_id):
        """{spell id: name} of every spell of the class, passives included."""
        out = dict(self.conn.execute(
            'SELECT spells.id, spell_names.name FROM spells JOIN spell_names'
            ' ON spell_names.spell = spells.id AND spell_names.language = ?'
            ' WHERE spells.class = ?', (TEXT_LANGUAGE, class_id)).fetchall())
        for spell in self._client_only(class_id):
            out[spell.id] = self._client_name(spell.id)
        return out

    def _client_name(self, spell_id):
        found = self.conn.execute(
            'SELECT name FROM client_spell_texts WHERE spell = ? AND language = ?',
            (spell_id, TEXT_LANGUAGE)).fetchone()
        return found[0] if found else str(spell_id)

    def class_mechanics(self, class_id):
        """((key, name, spell ids)) of the gauges and states named in the class's texts, a
        spell left out of the gauge a turn already pays its cost from."""
        texts = self.conn.execute(
            'SELECT spells.id, spell_text.normal FROM spells JOIN spell_text'
            ' ON spell_text.spell = spells.id AND spell_text.language = ?'
            ' WHERE spells.class = ? ORDER BY spells.id', (TEXT_LANGUAGE, class_id)).fetchall()
        priced = collections.defaultdict(set)
        for spell_id, costs in getattr(wakfu_sublimations.load(), 'SPELL_COSTS', {}).items():
            for resource, least, most in costs:
                if least < most:
                    priced[RESOURCE_GAUGES.get(resource)].add(spell_id)
        out = []
        for key, vocabulary in ((GAUGE, GAUGES), (STATE, STATES)):
            for name, pattern in vocabulary:
                ids = tuple(spell_id for spell_id, text in texts if pattern.search(text or '')
                            and spell_id not in priced.get(name, ()))
                if ids:
                    out.append((key, name, ids))
        return tuple(out)

    def given(self, class_id, level):
        """((key, name, spell ids)) of the AP, WP and bonuses the active spells castable at
        level give beside their hits, in the shape of class_mechanics."""
        passives = getattr(wakfu_sublimations.load(), 'PASSIVES', {})
        found = collections.OrderedDict((key, []) for key, _pattern, _other in GIVES)
        for spell_id, costs, shown in self.conn.execute(
                'SELECT spells.id, COALESCE(ap, mp, wp), spell_text.shown FROM spells JOIN spell_text'
                ' ON spell_text.spell = spells.id AND spell_text.language = ?'
                ' WHERE spells.class = ? ORDER BY spells.id', (TEXT_LANGUAGE, class_id)).fetchall():
            own = self.client_spell(spell_id)
            if (spell_id in passives or own is None and costs is None
                    or not self._unlocked(own, level)):
                continue
            for key in gives(shown):
                found[key].append(spell_id)
        return tuple((key, LABELS[key], tuple(ids)) for key, ids in found.items() if ids)

    @staticmethod
    def _unlocked(own, level):
        return own is None or rule('spells_castable_at_every_level') or own.castable_at(level)

    def spells(self, class_id, level):
        """Every castable spell of the class with a damage row at `level`."""
        level = max(1, min(level, TEXT_LEVEL))
        out = []
        for spell_id, branch, ap, mp, wp, reach in self.conn.execute(
                'SELECT id, element, ap, mp, wp, range FROM spells WHERE class = ?'
                ' ORDER BY id', (class_id,)).fetchall():
            own = self.client_spell(spell_id)
            if own is not None:
                ap, mp, wp = own.ap, own.mp, own.wp
                reach = '%d - %d' % own.range
            if not (ap or wp or mp) or not self._unlocked(own, level):
                continue
            effects = self.conn.execute(
                "SELECT position, element, value, is_percent, conditional, critical"
                " FROM spell_effects"
                " WHERE spell = ? AND level = ? AND kind = 'damage' ORDER BY position",
                (spell_id, level)).fetchall()
            if not effects:
                continue
            spell = self._spell(spell_id, branch, ap, mp, wp, reach, level, effects, own)
            if spell.rows or spell.skipped:
                out.append(spell)
        for own in self._client_only(class_id):
            if not (own.ap or own.wp or own.mp) or not self._unlocked(own, level):
                continue
            spell = self._client_only_spell(own, level)
            if spell.rows or spell.skipped:
                out.append(spell)
        return tuple(out)

    @staticmethod
    def _client_critical(own, row, text_critical, level, family='damage'):
        """(the client row, its critical at `level` or None) for a matched NORMAL row.

        Rows with the same action and parameters are interchangeable for the base. Their
        paired criticals are kept when one is the text's critical at 245; failing that, a
        CRITICAL row of the same action and criteria has it; failing that, the pairs
        stand. Of several, the one asking for the fewest states held wins, then the first
        in the tree: the encyclopedia shows the case where nobody holds a state.
        """
        twins = [(twin, own.critical_of(twin)) for twin in own.rows_of(family)
                 if (twin.action, twin.params) == (row.action, row.params)]
        twins = [(twin, other) for twin, other in twins if other is not None]
        if text_critical is not None:
            told = [(twin, other) for twin, other in twins
                    if other.value(TEXT_LEVEL) == text_critical]
            if not told:
                other = next((other for other in own.rows_of(
                    family, wakfu_client_spells.CRITICAL)
                    if (other.action, other.criteria) == (row.action, row.criteria)
                    and other.value(TEXT_LEVEL) == text_critical), None)
                if other is not None:
                    return row, other.value(level)
            twins = told or twins
        if not twins:
            return row, None
        twin, other = min(twins, key=lambda pair: _states_asked(pair[0]))
        return twin, other.value(level)

    def _carried_critical(self, own, position, text_critical, level):
        """The critical at `level` of a figure no damage row of the client holds, or None.

        The client keeps it beside another effect: the level of a state, a figure per point.
        The parameters with the encyclopedia's curve are the ones, when their critical is the
        text's at 245.
        """
        key = own.id, position
        if key not in self._carriers:
            _element, curve = wakfu_client_spells._harvest_curves(
                self.conn, own.id, 'damage').get(position, ('', ()))
            self._carriers[key] = next(
                ((paired, index) for row in own.rows
                 if row.branch == wakfu_client_spells.NORMAL
                 for index in range(len(row.params) // 2)
                 if curve and row.value(TEXT_LEVEL, index) == curve[-1]
                 and row.curve(index) == curve
                 for paired in [own.critical_of(row)]
                 if paired is not None and paired.value(TEXT_LEVEL, index) == text_critical),
                None)
        found = self._carriers[key]
        return found[0].value(level, found[1]) if found else None

    def _spell(self, spell_id, branch, ap, mp, wp, reach, level, effects, own=None):
        name = self.conn.execute(
            'SELECT name FROM spell_names WHERE spell = ? AND language = ?',
            (spell_id, TEXT_LANGUAGE)).fetchone()
        clauses, aligned, needs = self.clauses(spell_id)
        given = self.critical.get((spell_id, level))
        plain = [effect for effect in effects if not effect[3]]
        if given is not None and len(given) != len(plain):
            given = None
        status, matches = self.client_status(spell_id) if own is not None else (None, {})
        rows, skipped = [], []
        for position, element, value, is_percent, conditional, told in effects:
            element = (element or '').lower()
            if is_percent:
                skipped.append((position, 'a share of life, not a base damage'))
                continue
            if element not in DAMAGE_ELEMENTS:
                skipped.append((position, 'no mastery for element %s' % element))
                continue
            if aligned is None:
                if conditional or rows:
                    skipped.append((position, 'text not read, only the first '
                                              'always-landing row counts'))
                    continue
                keys, unless, mode, hits, row_reach, heading, cost = \
                    frozenset(), frozenset(), 'hit', 1, None, '', collections.Counter()
                text_critical = None
            else:
                (_kind, _value, text_critical, keys, unless, mode, hits, row_reach,
                 heading, cost) = clauses[aligned[position]]
            match = matches.get(position)
            exact = match is not None and match.status in (
                wakfu_client_spells.AGREE, wakfu_client_spells.ELEMENT_DIFFERS)
            critical = None
            if own is not None and not exact and level != TEXT_LEVEL:
                critical = self._carried_critical(own, position, text_critical, level)
            if exact:
                client_row, critical = self._client_critical(
                    own, match.row, text_critical, level)
            if critical is not None:
                read = CLIENT
            elif given is not None:
                critical = given[[effect[0] for effect in plain].index(position)]
                read = 'given'
            elif level == TEXT_LEVEL and text_critical is not None:
                critical, read = text_critical, 'encyclopedia'
            elif told is not None:
                critical, read = told, 'encyclopedia'
            else:
                critical = math.floor(value * rule('critical_multiplier'))
                read = 'x%s' % rule('critical_multiplier')
            if exact:
                value = client_row.value(level)
            rows.append(Row(position, element, value, critical, read, keys | needs,
                            unless, mode, hits, row_reach, heading, cost,
                            CLIENT if exact else HARVEST, bool(exact and client_row.is_area)))
        low, high = _range(reach)
        gap = status if status not in (None, wakfu_client_spells.AGREE) else None
        return Spell(spell_id, name[0] if name else str(spell_id),
                     (branch or '').lower() or None, int(ap or 0), int(wp or 0), int(mp or 0),
                     low, high, tuple(rows), tuple(skipped), aligned is not None,
                     self._mechanics[spell_id], 1 if own is None else own.unlock_level, gap)

    def _client_only_spell(self, own, level):
        """A spell only the client holds, with the damage rows nothing gates."""
        rows, skipped = [], []
        for position, row in enumerate(own.damage_rows()):
            inside = [action for action, _criterion, _index in row.signature[:-1]
                      if action != GROUP_ACTION]
            if row.element not in DAMAGE_ELEMENTS:
                skipped.append((position, 'the damage element is %s, with no mastery of its '
                                          'own' % row.element))
            elif row.criteria:
                skipped.append((position, 'the client gates it by a condition the model '
                                          'does not read'))
            elif inside:
                skipped.append((position, 'the client runs it inside another mechanism '
                                          '(action %d)' % inside[0]))
            else:
                base = row.value(level)
                paired = own.critical_of(row)
                critical = paired.value(level) if paired is not None \
                    else math.floor(base * rule('critical_multiplier'))
                rows.append(Row(
                    position, row.element, base, critical,
                    CLIENT if paired is not None else 'x%s' % rule('critical_multiplier'),
                    frozenset(), frozenset(), 'hit', 1, None, '', collections.Counter(),
                    CLIENT, row.is_area))
        return Spell(own.id, self._client_name(own.id), None, int(own.ap), int(own.wp),
                     int(own.mp), int(own.range[0]), int(own.range[1]), tuple(rows),
                     tuple(skipped), False, (), own.unlock_level, None)


    def _spell_name(self, spell_id):
        name = self.conn.execute(
            'SELECT name FROM spell_names WHERE spell = ? AND language = ?',
            (spell_id, TEXT_LANGUAGE)).fetchone()
        return name[0] if name else self._client_name(spell_id)

    def family_spells(self, class_id, level, family):
        """Every castable spell of the class with a row of the family at `level`.

        family: heal, armor, placement or hindrance. The rows come from the client spell
        table; a heal row the encyclopedia text explains keeps the text's conditions.
        """
        if family not in wakfu_family.FAMILIES:
            raise ValueError('family is one of %s, got %r' % (wakfu_family.FAMILIES, family))
        client = self.client()
        if client is None:
            return ()
        level = max(1, min(level, TEXT_LEVEL))
        branches = dict(self.conn.execute(
            'SELECT id, element FROM spells WHERE class = ?', (class_id,)).fetchall())
        out = []
        for own in client.class_spells(class_id):
            if not (own.ap or own.wp or own.mp) or not self._unlocked(own, level):
                continue
            spell = self._family_spell(own, family, level, branches.get(own.id))
            if spell.rows or spell.skipped:
                out.append(spell)
        return tuple(out)

    def _heal_text(self, own):
        """{client row id: (clause, requirements)} of the heal rows the text explains."""
        clauses, aligned, needs = self.clauses(own.id)
        if not aligned:
            return {}
        return {match.row.effect: (clauses[aligned[match.position]], needs)
                for match in wakfu_client_spells.match_harvest(self.client(), own.id, 'healing')
                if match.status in (wakfu_client_spells.AGREE,
                                    wakfu_client_spells.ELEMENT_DIFFERS)
                and match.position in aligned}

    def _family_row(self, own, row, family, level, trees, text):
        """The FamilyRow of a client row, or (None, why it is not a figure)."""
        if family == 'armor':
            reached, why = self._armor_recipients(own, row)
            if reached is None:
                return None, why
            paired = own.critical_of(row)
            return wakfu_family.FamilyRow(
                row.effect, row.action, 'armor', _before_points(own, row).value(level),
                _before_points(own, paired).value(level) if paired is not None else None,
                CLIENT if paired is not None else 'none', trees, recipients=reached), None
        if family == 'placement':
            cells = row.value(level) if row.family == 'push' else rule('teleport_cells')
            return wakfu_family.FamilyRow(
                row.effect, row.action, row.family, cells, None, 'none', trees), None
        if family == 'hindrance':
            return wakfu_family.FamilyRow(
                row.effect, row.action, wakfu_family.REMOVED[row.action], row.value(level),
                None, 'none', trees), None
        percent = False
        if len(row.params) >= 6 and row.params[4]:
            if row.params[4] not in wakfu_family.PERCENT_OF_MAXIMUM:
                return None, 'a share of the current or the lost life'
            percent = True
        clause, needs = text.get(row.effect, (None, frozenset()))
        _twin, critical = self._client_critical(
            own, row, clause[2] if clause else None, level, 'heal')
        base = row.value(level)
        if critical is not None:
            read = CLIENT
        else:
            critical, read = math.floor(base * rule('critical_multiplier')),                 'x%s' % rule('critical_multiplier')
        extra = {}
        if clause:
            keys, unless, mode, hits, reach, _heading, cost = clause[3:]
            extra = dict(conditions=keys | needs, unless=unless, mode=mode, hits=hits,
                         reach=reach, cost=cost)
        return wakfu_family.FamilyRow(row.effect, row.action, row.element, base, critical,
                                      read, trees, percent=percent, area=row.is_area,
                                      **extra), None

    def _armor_recipients(self, own, row):
        """(sides the row reaches, None), or (None, why the row is not a figure)."""
        found = self.recipients(own.id).get(row.effect)
        if found is None:
            return None, 'the recipient reader holds no row for it'
        outputs = frozenset(found.outputs)
        if outputs == {'unknown'}:
            if rule('unknown_recipient_rows_count'):
                return frozenset(('caster', 'allies')), None
            return None, 'the unit it lands on is unknown (%s)' % found.reason
        if not outputs & {'caster', 'possibly_caster', 'allies'}:
            return None, 'it lands on enemies only'
        return outputs, None

    def _family_spell(self, own, family, level, branch):
        text = self._heal_text(own) if family == 'heal' else {}
        wanted = wakfu_family.CLIENT_FAMILIES[family]
        rows, skipped = [], []
        for row in own.rows:
            if row.branch != wakfu_client_spells.NORMAL or row.family not in wanted:
                continue
            inside = [action for action, _criterion, _index in row.signature[:-1]
                      if action != GROUP_ACTION]
            if inside:
                skipped.append((row.effect, 'the client runs it inside another mechanism '
                                            '(action %d)' % inside[0], ()))
                continue
            trees, unread = [], set()
            for criterion in row.criteria:
                tree, names = wakfu_family.prepare(criterion)
                trees.append(tree)
                unread |= names
            if unread:
                skipped.append((row.effect, 'a criterion with %s' % ', '.join(sorted(unread)),
                                tuple(sorted(unread))))
                continue
            built, why = self._family_row(own, row, family, level, tuple(trees), text)
            if built is None:
                skipped.append((row.effect, why, ()))
            else:
                rows.append((row, built))
        if family == 'armor':
            rows, dropped = _brackets(rows)
            skipped.extend((one, 'a copy or a bracket of a larger row of the same action', ())
                           for one in dropped)
            skipped.extend((built.id, MAY_REACH_CASTER, ()) for _row, built in rows
                           if 'possibly_caster' in built.recipients)
        return wakfu_family.FamilySpell(
            own.id, self._spell_name(own.id), own.breed, (branch or '').lower() or None,
            int(own.ap), int(own.wp), int(own.mp), int(own.range[0]), int(own.range[1]),
            own.unlock_level, level, tuple(built for _row, built in rows), tuple(skipped))


def _before_points(own, row):
    """The figure of a row before the points the caster has left add to it.

    Under 6 MP the client gives Six Roses a figure plus a share of it per MP; from 6 MP on, a
    flat row that holds the whole share. The text prints the first, and so do its damage rows.
    """
    for depth in range(1, len(row.signature)):
        action, _criterion, index = row.signature[depth]
        for one in own.rows:
            if one.branch != row.branch or one.family != row.family \
                    or len(one.signature) <= depth or one.signature[:depth] != row.signature[:depth] \
                    or one.signature[depth][2] >= index \
                    or not POINTS_LEFT.search(one.signature[depth][1]):
                continue
            above = next(two for two in own.rows if two.branch == one.branch
                         and two.signature == one.signature[:-1])
            if above.action == PER_POINT and len(above.params) >= 18:
                return row._replace(params=above.params[16:18])
    return row


class Turn(collections.namedtuple(
        'Turn', 'damage casts elements stance counted dropped usable settings unmodelled')):
    """Best turn: expected damage, spell ids in cast order, {element: damage}.

    counted: (spell id, row position, condition keys, heading) of the conditional
    rows of the cast spells; dropped: the same for the rows of every usable spell
    the conditions leave out. unmodelled: (spell ids, key, detail) of what the
    usable spells do to damage that no counted row carries, and of the class
    mechanics best_turn was given.
    """


def _hit_element(row, totals):
    """The element whose share of the damage a hit takes: its own, and on Light the one of the
    highest mastery, the first of fire, water, earth and air on a tie, as the client tests it."""
    if row.element != 'light':
        return row.element
    return max(wakfu_value.ELEMENTS, key=lambda one: totals.get(wakfu_value.MASTERY_OF[one], 0))


def _hit(row, totals, reach, orientation, accepted, damage_inflicted, chance, targets=1):
    element = _hit_element(row, totals)
    own = totals.get(wakfu_value.MASTERY_OF[element], 0)
    damage_inflicted += totals.get(wakfu_value.ELEMENT_DAMAGE[element], 0)
    if row.element == 'light':
        damage_inflicted += totals.get(wakfu_value.LIGHT_DAMAGE, 0)
        if not rule('light_uses_best_element_mastery'):
            own = 0
    mastery = (own + totals.get(wakfu_value.ELEMENTAL_MASTERY, 0)
               + totals.get(wakfu_value.REACH_MASTERY[row.reach or reach], 0))
    factor = 1.0
    if orientation == 'rear':
        mastery += totals.get('backstab_bonus', 0)
        factor = rule('rear_hit_multiplier')
    elif orientation == 'side':
        factor = rule('side_hit_multiplier')
    if BERSERK in accepted:
        mastery += totals.get('berserk_dmg', 0)
    normal = wakfu_value.hit_damage(
        row.base, mastery, orientation=factor,
        damage_inflicted=damage_inflicted + totals.get(wakfu_value.NORMAL_DAMAGE, 0))
    critical = wakfu_value.hit_damage(
        row.critical, mastery + totals.get('critical_bonus', 0), orientation=factor,
        damage_inflicted=damage_inflicted + totals.get(wakfu_value.CRITICAL_DAMAGE, 0))
    hits = row.hits * targets if row.area and targets != 1 else row.hits
    return hits * ((1 - chance) * normal + chance * critical)


def holds(key, accepted):
    if key.startswith(NOT):
        return key[len(NOT):] not in accepted
    return key in accepted


def lands(row, accepted):
    if EVENT in row.conditions and not rule('later_event_rows_count'):
        return False
    return (all(holds(key, accepted) for key in row.conditions - {EVENT})
            and not (row.unless and all(holds(key, accepted) for key in row.unless)))


def counted_rows(spell, totals, reach, orientation, accepted, damage_inflicted=0, targets=1):
    """[(row, expected damage)] of the rows one cast counts; an area row hits targets units."""
    chance = wakfu_value.critical_chance(totals.get('ferocity', 0))
    hits, adds, instead = [], [], []
    for row in spell.rows:
        if not lands(row, accepted):
            continue
        worth = _hit(row, totals, reach, orientation, accepted, damage_inflicted, chance,
                     targets)
        {'instead': instead, 'adds': adds}.get(row.mode, hits).append((row, worth))
    if instead:
        hits = [max(instead, key=lambda one: one[1])]
    return hits + adds


def cast_damage(spell, totals, reach, orientation, accepted, damage_inflicted=0, targets=1):
    """(expected damage of one cast, {element: part of it}, cost change)."""
    cost = collections.Counter()
    for row in spell.rows:
        if lands(row, accepted):
            for key, change in row.cost.items():
                cost[key] = change
    parts = collections.Counter()
    for row, worth in counted_rows(spell, totals, reach, orientation, accepted,
                                   damage_inflicted, targets):
        parts[row.element] += worth
    return sum(parts.values()), parts, cost


def reaches(spell, reach):
    if reach == 'melee':
        return spell.low <= rule('melee_mastery_up_to_cells')
    return spell.high > rule('melee_mastery_up_to_cells')


def natural_reach(spell, reach):
    """The reach asked for when the spell has it, else the one it has."""
    if reach and reaches(spell, reach):
        return reach
    return 'distance' if reaches(spell, 'distance') else 'melee'


def targets_of(role):
    """Units an area row hits: area_targets for an area role, 1 otherwise."""
    return rule('area_targets') if getattr(role, 'target', 'single') == 'area' else 1


def castable(spell, elements):
    """A spell of the role's elements; a spell of no branch is anyone's."""
    return spell.branch is None or spell.branch in elements


def game_limits(level):
    """The limits and slots options of a turn of a character of this level, from the client."""
    return {'limits': wakfu_sublimations.cast_limits(),
            'slots': wakfu_sublimations.active_slots_open(level) or None}


def most_casts(limits, spell_id, cost, points, otherwise):
    """Casts of one spell a turn may hold on one target.

    limits: {spell id: casts, or None where the game sets no limit}; there the points decide.
    A spell limits does not name, or that costs nothing, has `otherwise`.
    """
    if limits is None or spell_id not in limits:
        return otherwise
    if limits[spell_id] is not None:
        return limits[spell_id]
    paid = [have // price for have, price in zip(points, cost) if price]
    return min(paid) if paid else otherwise


#: The most runes a character holds, one of each element
MOST_RUNES = 4


class ClassGauge:
    """The resource of a class at the start of a fight, and what each cast takes and gives back.

    name: the client's name of the resource. start: what the WP of the character fill, the most
    it can hold too. wp_taken: the WP turned into it. A rune of an element is made by the first
    cast that deals or heals in it while none is held.
    """

    def __init__(self, name, record, costs, wp):
        self.name = name
        self.wp = wp
        self.start = int(record['per_wp'] * wp)
        if record['most'] is not None:
            self.start = min(self.start, record['most'])
        self.wp_taken = self.start if record['takes_wp'] else 0
        self.per_wp = 0 if record['takes_wp'] else record['per_wp']
        self.rune = record['rune']
        self.spells = record['spells']
        self.costs = {ident: next((one[1:] for one in found if one[0] == name), (0, 0))
                      for ident, found in costs.items()}

    def cost(self, spell_id, held=0, wp=0):
        """What a cast takes with that many runes held; the WP it costs come out of it too."""
        least, most = self.costs.get(spell_id, (0, 0))
        return least + (most - least) * held // MOST_RUNES + self.per_wp * wp

    def cast(self, spell_id, left, runes, wp=0):
        """(what is left, runes held) after a cast, None when too little is left for it."""
        left -= self.cost(spell_id, len(runes), wp)
        if left < 0:
            return None
        element, taken = self.spells.get(spell_id, (None, ()))
        makes = self.rune and element in wakfu_value.ELEMENTS and element not in runes
        for asked, gain in taken:
            if asked in runes:
                left, runes = left + gain, runes - {asked}
                break
            if asked == len(runes):
                left, runes = left + gain, frozenset()
                break
        if makes:
            left, runes = left + self.rune, runes | {element}
        return min(left, self.start), runes

    def order(self, casts, wp_of):
        """The spell ids in an order the gauge allows, the nearest to theirs, None when it
        allows none. wp_of: {spell id: WP}."""
        kinds = list(dict.fromkeys(casts))
        failed = set()

        def search(counts, left, runes):
            if not any(counts):
                return ()
            if (counts, left, runes) in failed:
                return None
            for index, ident in enumerate(kinds):
                if not counts[index]:
                    continue
                after = self.cast(ident, left, runes, wp_of.get(ident, 0))
                found = after and search(
                    counts[:index] + (counts[index] - 1,) + counts[index + 1:], *after)
                if found is not None:
                    return (ident,) + found
            failed.add((counts, left, runes))
            return None

        return search(tuple(casts.count(ident) for ident in kinds), self.start, frozenset())

    def account(self, casts, wp_of):
        """{'name', 'wp', 'start', 'spent', 'back'} of casts in that order, None when they take
        nothing of it."""
        left, runes, spent = self.start, frozenset(), 0
        for ident in casts:
            spent += self.cost(ident, len(runes), wp_of.get(ident, 0))
            left, runes = self.cast(ident, left, runes, wp_of.get(ident, 0))
        if not spent:
            return None
        return {'name': self.name, 'wp': self.wp, 'start': self.start, 'spent': spent,
                'back': left - self.start + spent}


def class_gauge(spells, totals):
    """The ClassGauge of the class these spells are of, None for a class without one or while
    the generated block does not hold it."""
    block = wakfu_sublimations.load()
    for name, record in getattr(block, 'GAUGES', {}).items():
        if any(spell.id in record['spells'] for spell in spells):
            return ClassGauge(name, record, block.SPELL_COSTS, max(int(totals.get('wp', 0)), 0))
    return None


def _within_gauge(options, ap, wp, mp, slots, gauge):
    """(damage, spell ids) of the best casts that some order keeps within the gauge.

    Branch and bound over the casts of each spell, the bound being what the AP left are worth
    with neither WP, MP nor gauge to pay."""
    options = sorted(options, key=lambda one: -one[1] / max(one[2][0], 0.5))
    wp_of = {spell_id: cost[1] for spell_id, _worth, cost, _limit in options}
    bounds = [[0.0] * (ap + 1)]
    for _spell, worth, cost, limit in reversed(options):
        after = bounds[0]
        bounds.insert(0, [max(after[left - cost[0] * times] + worth * times
                              for times in range(limit + 1) if cost[0] * times <= left)
                          for left in range(ap + 1)])
    best = [(0.0, ())]

    def search(index, left, damage, casts, used):
        if damage + bounds[index][left[0]] <= best[0][0] + 1e-9:
            return
        if index == len(options):
            found = gauge.order(casts, wp_of)
            if found is not None:
                best[0] = (damage, found)
            return
        spell_id, worth, cost, limit = options[index]
        for times in range(limit if slots is None or used < slots else 0, -1, -1):
            after = tuple(have - price * times for have, price in zip(left, cost))
            if min(after) >= 0:
                search(index + 1, after, damage + worth * times, casts + (spell_id,) * times,
                       used + bool(times))

    search(0, (ap, wp, mp), 0.0, (), 0)
    return best[0]


def rotation(options, ap, wp, mp, slots=None, gauge=None):
    """(damage, spell ids) of the best bounded knapsack.

    options: [(spell id, damage, (AP, WP, MP) cost, most casts)]. slots: the most different
    spells a turn may cast. gauge: the ClassGauge the casts must stay within, in the order
    given back.
    """
    found = _best_casts(options, ap, wp, mp, slots)
    if gauge is None:
        return found
    ordered = gauge.order(found[1], {spell_id: cost[1] for spell_id, _, cost, _ in options})
    return _within_gauge(options, ap, wp, mp, slots, gauge) if ordered is None else (
        found[0], ordered)


def _best_casts(options, ap, wp, mp, slots):
    best = {(0, 0, 0): (0.0, ())}
    for spell_id, worth, cost, limit in options:
        for _ in range(limit):
            grown = dict(best)
            for (used_ap, used_wp, used_mp), (damage, casts) in best.items():
                state = (used_ap + cost[0], used_wp + cost[1], used_mp + cost[2])
                if state[0] > ap or state[1] > wp or state[2] > mp:
                    continue
                if grown.get(state, (-1.0,))[0] < damage + worth:
                    grown[state] = (damage + worth, casts + (spell_id,))
            best = grown
    found = max(best.values(), key=lambda one: (one[0], -len(one[1])))
    if slots is None or len(set(found[1])) <= slots:
        return found
    best = {(0, 0, 0, 0): (0.0, ())}
    for spell_id, worth, cost, limit in options:
        grown = dict(best)
        for (used_ap, used_wp, used_mp, used), (damage, casts) in best.items():
            if used == slots:
                continue
            for times in range(1, limit + 1):
                state = (used_ap + cost[0] * times, used_wp + cost[1] * times,
                         used_mp + cost[2] * times, used + 1)
                if state[0] > ap or state[1] > wp or state[2] > mp:
                    break
                if grown.get(state, (-1.0,))[0] < damage + worth * times:
                    grown[state] = (damage + worth * times, casts + (spell_id,) * times)
        best = grown
    return max(best.values(), key=lambda one: (one[0], -len(one[1])))


def _stance_options(usable, chosen):
    present = set()
    for spell in usable:
        for row in spell.rows:
            present |= row.conditions
    for group in STANCES:
        if present & set(group) and not chosen & set(group):
            return list(group)
    return [None]


def movement_split(role, mp):
    """(MP left for spells, MP spent moving) of a turn with `mp` MP, from role.movement.

    role.movement is the share of MP spent moving, 0 to 1; None spends none.
    """
    share = getattr(role, 'movement', None) or 0.0
    moving = min(mp, int(math.ceil(mp * share - 1e-9)))
    return mp - moving, moving


def stood_still(role, moving):
    """Whether a row that needs the caster not to have moved counts.

    A role that states no movement share takes the caster_does_not_move rule.
    """
    if getattr(role, 'movement', None) is None:
        return rule('caster_does_not_move')
    return not moving


def inflicted_on(role, totals, accepted, aura=None):
    """Percent damage inflicted of a hit: the role's, the build's and, on a target standing
    in the class aura, the aura's."""
    inflicted = role.damage_inflicted + totals.get('final_dmg_in_percent', 0)
    if aura is not None and AURA in accepted:
        inflicted += aura.damage
    return inflicted


def best_turn(spells, role, totals, conditions=(), orientation='front',
              casts_per_spell=None, wp=None, mp=None, class_mechanics=(), aura=None,
              limits=None, slots=None):
    """Best expected damage of one turn on one enemy.

    role: a wakfu_value.DamageDealer (elements, reach, % damage inflicted, movement);
    conditions: keys the role adds to DEFAULT_CONDITIONS, see LABELS. A class
    with stances gets its best one unless conditions name one. mp: the turn's MP
    before the role's movement takes its share. class_mechanics: from
    SpellBook.class_mechanics, listed in unmodelled in place of the gauges the
    usable spells name. aura: the class's wakfu_aura.Aura; its damage share counts when
    conditions hold AURA. limits: see most_casts; slots: see rotation.
    """
    if orientation not in ('front', 'side', 'rear'):
        raise ValueError('orientation is front, side or rear, got %r' % orientation)
    casts_per_spell = casts_per_spell or rule('casts_per_spell_per_turn')
    ap = int(totals.get('ap', 0))
    wp = int(min(totals.get('wp', 0), rule('wp_spent_per_turn') if wp is None else wp))
    gauge = class_gauge(spells, totals)
    if gauge is not None:
        wp = max(min(wp, int(totals.get('wp', 0)) - gauge.wp_taken), 0)
    mp, moving = movement_split(
        role, int(max(totals.get('mp', 0) if mp is None else mp, 0)))
    targets = targets_of(role)
    chosen = set(DEFAULT_CONDITIONS) | set(conditions)
    if stood_still(role, moving):
        chosen.add(STILL)
    inflicted = inflicted_on(role, totals, chosen, aura)

    usable = [spell for spell in spells
              if castable(spell, role.elements) and reaches(spell, role.reach)]
    best = None
    for stance in _stance_options(usable, chosen):
        accepted = frozenset(chosen | ({stance} if stance else set()))
        worths, options = {}, []
        for spell in usable:
            worth, parts, change = cast_damage(
                spell, totals, role.reach, orientation, accepted, inflicted, targets)
            if worth <= 0:
                continue
            cost = (max(spell.ap + change['ap'], 0), max(spell.wp + change['wp'], 0),
                    max(spell.mp + change['mp'], 0))
            worths[spell.id] = parts
            options.append((spell.id, worth, cost, most_casts(
                limits, spell.id, cost, (ap, wp, mp), casts_per_spell)))
        damage, casts = rotation(options, ap, wp, mp, slots, gauge)
        if best is None or damage > best[0]:
            best = (damage, casts, stance, accepted, worths)

    damage, casts, stance, accepted, worths = best
    elements = collections.Counter()
    for spell_id in casts:
        elements.update(worths[spell_id])
    cast = set(casts)
    if stance and not any(stance in row.conditions for spell in usable
                          if spell.id in cast for row in spell.rows):
        accepted, stance = accepted - {stance}, None

    counted, dropped = [], []
    for spell in usable:
        for row in spell.rows:
            if not (row.conditions - DEFAULT_CONDITIONS or row.unless
                    or ENEMY in row.conditions):
                continue
            keys = sorted(row.conditions) + [_opposite(key) for key in sorted(row.unless)]
            entry = (spell.id, row.position, tuple(keys), row.heading)
            if not lands(row, accepted):
                dropped.append(entry)
            elif spell.id in cast:
                counted.append(entry)
    settings = {'ap': ap, 'wp': wp, 'mp': mp, 'mp_moving': moving,
                'casts_per_spell': casts_per_spell, 'orientation': orientation,
                'conditions': tuple(sorted(accepted)),
                'gauge': gauge and gauge.account(casts, {one.id: one.wp for one in usable})}
    return Turn(damage, casts, dict(elements), stance, tuple(counted), tuple(dropped),
                tuple(spell.id for spell in usable), settings,
                _unmodelled(usable, class_mechanics))


def _brackets(rows):
    """(rows kept, ids dropped): armor rows of one action with the same criteria and the same
    sides are brackets of one figure, and with the same parameters copies of one figure; the
    largest stands, and a copy that reaches other sides adds them to the one that stands."""
    kept = list(rows)
    for key in (lambda row, built: (row.action, row.criteria, built.recipients),
                lambda row, built: (row.action, row.params)):
        best, sides = {}, collections.defaultdict(frozenset)
        for row, built in kept:
            sides[key(row, built)] |= built.recipients or frozenset()
            if key(row, built) not in best or built.base > best[key(row, built)][1].base:
                best[key(row, built)] = (row, built)
        kept = [(row, built if built.recipients is None
                 else built._replace(recipients=sides[key(row, built)]))
                for row, built in kept if best[key(row, built)][0] is row]
    standing = {pair[1].id for pair in kept}
    return kept, tuple(built.id for _row, built in rows if built.id not in standing)


def _states_asked(row):
    """How many states a client row needs held, the states it asks to be absent left out."""
    return sum(len(HELD_STATE.findall(criterion)) for criterion in row.criteria)


def _opposite(key):
    return key[len(NOT):] if key.startswith(NOT) else 'not ' + key


def _unmodelled(usable, class_mechanics=()):
    out, gauges = [], collections.OrderedDict()
    for spell in usable:
        if spell.gap:
            out.append(((spell.id,), GAP, 'encyclopedia figures kept: %s' % spell.gap))
        for position, reason in spell.skipped:
            out.append(((spell.id,), SKIPPED, 'row %d, %s' % (position, reason)))
        for key, detail in spell.mechanics:
            if key == GAUGE:
                gauges.setdefault(detail, []).append(spell.id)
            else:
                out.append(((spell.id,), key, detail))
    if class_mechanics:
        told = {spell.id for spell in usable
                if any(key == 'damage bonus' for key, _detail in spell.mechanics)}
        for key, name, ids in class_mechanics:
            left = tuple(one for one in ids if key != BONUS or one not in told)
            if left and key != HEAL_BONUS:
                out.append((left, key, name))
    else:
        out.extend((tuple(ids), GAUGE, name) for name, ids in gauges.items())
    return tuple(out)


def heals_performed(totals, accepted, aura=None):
    """The percent of heals performed: the build's and, in it, the class aura's."""
    return totals.get(wakfu_value.FINAL_HEAL, 0) + (
        aura.heal if aura is not None and AURA in accepted else 0)


def _heal_worth(row, spell, totals, reach, accepted, chance, performed=0):
    """Expected heal of one row: base and critical with the heal mastery, no resistance.

    performed: percent of heals performed, the build's and, on an ally standing in it, the
    class aura's.
    """
    if row.element == 'light':
        own = max(totals.get(wakfu_value.MASTERY_OF[e], 0) for e in wakfu_value.ELEMENTS) \
            if rule('light_uses_best_element_mastery') else 0
    elif row.element in wakfu_value.MASTERY_OF:
        own = totals.get(wakfu_value.MASTERY_OF[row.element], 0)
    else:
        own = 0
    if wakfu_family.self_aimed(spell):
        kind = 'melee' if rule('self_heal_uses_melee_mastery') else row.reach or reach
    else:
        kind = row.reach or natural_reach(spell, reach)
    mastery = (totals.get('heal_in_percent', 0) + totals.get(wakfu_value.ELEMENTAL_MASTERY, 0)
               + own + totals.get(wakfu_value.REACH_MASTERY.get(
                   kind, wakfu_value.REACH_MASTERY['distance']), 0))
    if BERSERK in accepted and rule('berserk_mastery_heals'):
        mastery += totals.get('berserk_dmg', 0)
    base, critical = row.base, row.critical
    bonus = totals.get('critical_bonus', 0) if rule('critical_mastery_heals') else 0
    if row.percent:
        life = wakfu_defense.life(spell.level, totals)
        base, critical = math.floor(life * base / 100), math.floor(life * critical / 100)
        if not rule('percent_heals_use_heal_mastery'):
            mastery, bonus = 0, 0
    normal, hurt = (
        wakfu_value.hit_damage(figure, masteries) * (1 + max(
            performed + totals.get(key, 0), rule('heals_performed_floor_percent')) / 100)
        for figure, masteries, key in (
            (base, mastery, wakfu_value.NORMAL_HEAL),
            (critical, mastery + bonus, wakfu_value.CRITICAL_HEAL)))
    return row.hits * ((1 - chance) * normal + chance * hurt)


def _reaches(row, recipient):
    """Whether an armor row counts for the caster or for the allies."""
    if recipient is None or row.recipients is None:
        return True
    if recipient == 'allies':
        return 'allies' in row.recipients
    return 'caster' in row.recipients or (
        'possibly_caster' in row.recipients
        and rule('possibly_caster_rows_count_on_the_life_side'))


def family_cast(spell, family, totals, reach, accepted, context, recipient=None, aura=None):
    """(value of one cast, {part: value}, cost change) of a spell for a family turn.

    heal: expected health points; armor: armor points of the rows that reach the recipient
    (caster or allies; every landing row without one); placement: cells moved; hindrance:
    points removed after the willpower share.
    """
    landing = [row for row in spell.rows
               if lands(row, accepted) and wakfu_family.row_holds(row, spell, context)]
    cost = collections.Counter()
    for row in landing:
        for key, change in row.cost.items():
            cost[key] = change
    parts = collections.Counter()
    if family == 'heal':
        chance = wakfu_value.critical_chance(totals.get('ferocity', 0))
        performed = heals_performed(totals, accepted, aura)
        hits, adds, instead = [], [], []
        for row in landing:
            worth = _heal_worth(row, spell, totals, reach, accepted, chance, performed)
            {'instead': instead, 'adds': adds}.get(row.mode, hits).append((row, worth))
        if instead:
            hits = [max(instead, key=lambda one: one[1])]
        for row, worth in hits + adds:
            parts[row.element] += worth
    elif family == 'armor':
        for row in landing:
            if _reaches(row, recipient):
                parts['armor'] += row.base
    elif family == 'placement':
        for row in landing:
            parts[row.element] += row.base
    else:
        share = wakfu_family.removal_share(totals.get('willpower', 0))
        for row in landing:
            parts[row.element] += row.base * share
    return sum(parts.values()), parts, cost


def _family_unmodelled(usable, class_mechanics=(), recipient=None, family=None):
    out = []
    for spell in usable:
        for row_id, reason, functions in spell.skipped:
            if reason == MAY_REACH_CASTER and recipient != 'caster':
                continue
            if functions:
                out.append(((spell.id,), UNREAD, 'row %d, %s' % (row_id, ', '.join(functions))))
            else:
                out.append(((spell.id,), SKIPPED, 'row %d, %s' % (row_id, reason)))
    out.extend((tuple(ids), key, name) for key, name, ids in class_mechanics
               if key != BONUS and (key != HEAL_BONUS or family == 'heal'))
    return tuple(out)


def _context(spell, family, reach, held, deck, areas=frozenset()):
    return wakfu_family.Context(wakfu_family.AIM[family], wakfu_family.distance(spell, reach),
                                held, frozenset(deck), spell.breed, areas)


def family_turn(spells, family, role, totals, conditions=(), casts_per_spell=None, wp=None,
                mp=None, states=None, deck=(), class_mechanics=(), recipient=None, aura=None,
                limits=None, slots=None):
    """Best turn of a family on one target: the value of the casts, spell ids in order.

    A Turn whose damage field holds the family's value and whose elements field holds
    its parts. states: {client state id: level} the caster holds (a set means level 1),
    deck: ids of the passives chosen; a state not given is not held. The rows no policy
    function reads are in unmodelled, never in the value. recipient: caster or allies, the
    side the armor rows must reach; None counts every landing row. aura: the class's
    wakfu_aura.Aura; when conditions hold AURA, its heal share counts and the target stands in
    its areas. limits: see most_casts; slots: see rotation.
    """
    if family not in wakfu_family.FAMILIES:
        raise ValueError('family is one of %s, got %r' % (wakfu_family.FAMILIES, family))
    if recipient is not None and recipient not in RECIPIENTS:
        raise ValueError('recipient is one of %s, got %r' % (RECIPIENTS, recipient))
    casts_per_spell = casts_per_spell or rule('casts_per_spell_per_turn')
    ap = int(totals.get('ap', 0))
    wp = int(min(totals.get('wp', 0), rule('wp_spent_per_turn') if wp is None else wp))
    gauge = class_gauge(spells, totals)
    if gauge is not None:
        wp = max(min(wp, int(totals.get('wp', 0)) - gauge.wp_taken), 0)
    mp, moving = movement_split(
        role, int(max(totals.get('mp', 0) if mp is None else mp, 0)))
    chosen = set(DEFAULT_CONDITIONS) | set(conditions)
    if stood_still(role, moving):
        chosen.add(STILL)
    held = dict(states) if isinstance(states, dict) else {key: 1 for key in states or ()}
    areas = aura.areas if aura is not None and AURA in chosen else frozenset()
    reach = getattr(role, 'reach', 'distance')
    elements = getattr(role, 'elements', ())

    if family == 'damage':
        usable = [spell for spell in spells if not elements or castable(spell, elements)]
    else:
        usable = list(spells)
    best = None
    for stance in _stance_options(usable, chosen):
        accepted = frozenset(chosen | ({stance} if stance else set()))
        parts, options = {}, []
        for spell in usable:
            worth, spell_parts, change = family_cast(
                spell, family, totals, reach, accepted,
                _context(spell, family, reach, held, deck, areas), recipient, aura)
            if worth <= 0:
                continue
            cost = (max(spell.ap + change['ap'], 0), max(spell.wp + change['wp'], 0),
                    max(spell.mp + change['mp'], 0))
            parts[spell.id] = spell_parts
            options.append((spell.id, worth, cost, most_casts(
                limits, spell.id, cost, (ap, wp, mp), casts_per_spell)))
        value, casts = rotation(options, ap, wp, mp, slots, gauge)
        if best is None or value > best[0]:
            best = (value, casts, stance, accepted, parts)

    value, casts, stance, accepted, parts = best
    total = collections.Counter()
    for spell_id in casts:
        total.update(parts[spell_id])
    cast = set(casts)
    if stance and not any(stance in row.conditions for spell in usable
                          if spell.id in cast for row in spell.rows):
        accepted, stance = accepted - {stance}, None

    counted, dropped = [], []
    for spell in usable:
        context = _context(spell, family, reach, held, deck, areas)
        for row in spell.rows:
            if not (row.conditions - DEFAULT_CONDITIONS or row.unless or row.trees):
                continue
            keys = sorted(row.conditions) + [_opposite(key) for key in sorted(row.unless)]
            entry = (spell.id, row.id, tuple(keys), '')
            if not (lands(row, accepted) and wakfu_family.row_holds(row, spell, context)):
                dropped.append(entry)
            elif spell.id in cast:
                counted.append(entry)
    settings = {'ap': ap, 'wp': wp, 'mp': mp, 'mp_moving': moving,
                'casts_per_spell': casts_per_spell, 'family': family,
                'conditions': tuple(sorted(accepted)), 'states': tuple(sorted(held)),
                'deck': tuple(sorted(deck)),
                'gauge': gauge and gauge.account(casts, {one.id: one.wp for one in usable})}
    return Turn(value, casts, dict(total), stance, tuple(counted), tuple(dropped),
                tuple(spell.id for spell in usable), settings,
                _family_unmodelled(usable, class_mechanics, recipient, family))


def _plus(totals, key, amount=1):
    out = collections.Counter(totals)
    out[key] += amount
    return out


#: Stats a family's turn moves besides AP
FAMILY_STATS = {
    'heal': ('heal_in_percent', wakfu_value.FINAL_HEAL, wakfu_value.NORMAL_HEAL,
             wakfu_value.CRITICAL_HEAL, 'critical_bonus', 'ferocity',
             'melee_dmg', 'ranged_dmg', 'wp', 'mp') + tuple(wakfu_value.MASTERY_OF.values()),
    'armor': ('wp',),
    'placement': ('mp', 'wp'),
    'hindrance': ('willpower', 'wp'),
}


class TurnModel:
    """The damage side of the value from a class's best turn, for wakfu_value.

        model = TurnModel(book.spells(class_id, level), role)
        wakfu_value.solve(structure, level, role, forbidden, turn=model)

    family: 'damage' (the default), or heal, armor, placement or hindrance, whose spells
    come from book.family_spells(class_id, level, family); the turn then holds that
    family's value in its damage field. options go to best_turn or family_turn.
    """

    def __init__(self, spells, role, family='damage', **options):
        if family != 'damage' and family not in wakfu_family.FAMILIES:
            raise ValueError('family is damage or one of %s, got %r'
                             % (wakfu_family.FAMILIES, family))
        self.spells = collections.OrderedDict((spell.id, spell) for spell in spells)
        self.role = role
        self.family = family
        self.options = options

    def best(self, totals):
        if self.family == 'damage':
            return best_turn(tuple(self.spells.values()), self.role, totals, **self.options)
        return family_turn(tuple(self.spells.values()), self.family, self.role, totals,
                           **self.options)

    def damage(self, totals):
        return self.best(totals).damage

    def _mastery_keys(self, row, totals, orientation, accepted):
        keys = [wakfu_value.REACH_MASTERY[row.reach or self.role.reach]]
        if row.element != 'light':
            keys.append(wakfu_value.MASTERY_OF[row.element])
        elif rule('light_uses_best_element_mastery'):
            order = list(self.role.elements) + [
                element for element in wakfu_value.ELEMENTS if element not in self.role.elements]
            keys.append(wakfu_value.MASTERY_OF[max(
                order, key=lambda element: totals.get(wakfu_value.MASTERY_OF[element], 0))])
        if orientation == 'rear':
            keys.append('backstab_bonus')
        if BERSERK in accepted:
            keys.append('berserk_dmg')
        return keys

    def weights(self, totals):
        """{stat key: percent of the turn per point just above totals}, the rotation held.

        AP is the best turn one AP up. Elemental mastery has no weight of its own:
        the solver adds the four element weights.
        """
        if self.family != 'damage':
            return self._family_weights(totals)
        turn = self.best(totals)
        if turn.damage <= 0:
            return {}
        orientation = turn.settings['orientation']
        accepted = frozenset(turn.settings['conditions'])
        reach = self.role.reach
        inflicted = inflicted_on(self.role, totals, accepted, self.options.get('aura'))
        chance = wakfu_value.critical_chance(totals.get('ferocity', 0))
        targets = targets_of(self.role)
        every = _plus(totals, wakfu_value.ELEMENTAL_MASTERY)
        critical = _plus(totals, 'critical_bonus')
        ferocity = _plus(totals, 'ferocity')
        on_some_hits = {key: _plus(totals, key) for key in (
            wakfu_value.NORMAL_DAMAGE, wakfu_value.CRITICAL_DAMAGE, wakfu_value.LIGHT_DAMAGE)}
        on_an_element = {element: _plus(totals, key)
                         for element, key in wakfu_value.ELEMENT_DAMAGE.items()}
        gains = collections.Counter()
        for spell_id in turn.casts:
            spell = self.spells[spell_id]
            for row, worth in counted_rows(spell, totals, reach, orientation, accepted,
                                           inflicted, targets):
                per_point = _hit(row, every, reach, orientation, accepted, inflicted,
                                 chance, targets) - worth
                for key in self._mastery_keys(row, totals, orientation, accepted):
                    gains[key] += per_point
                gains['critical_bonus'] += _hit(row, critical, reach, orientation, accepted,
                                                inflicted, chance, targets) - worth
                for key, moved in on_some_hits.items():
                    gains[key] += _hit(row, moved, reach, orientation, accepted, inflicted,
                                       chance, targets) - worth
                element = _hit_element(row, totals)
                gains[wakfu_value.ELEMENT_DAMAGE[element]] += _hit(
                    row, on_an_element[element], reach, orientation, accepted, inflicted,
                    chance, targets) - worth
            gains['ferocity'] += (
                cast_damage(spell, ferocity, reach, orientation, accepted, inflicted,
                            targets)[0]
                - cast_damage(spell, totals, reach, orientation, accepted, inflicted,
                              targets)[0])
        weights = {key: 100 * gain / turn.damage for key, gain in gains.items() if gain > 0}
        weights['ap'] = 100 * (self.damage(_plus(totals, 'ap')) - turn.damage) / turn.damage
        return weights

    def _family_weights(self, totals):
        """{stat key: percent of the family's turn per point just above totals}."""
        here = self.damage(totals)
        if here <= 0:
            return {}
        keys = ['ap'] + list(FAMILY_STATS[self.family])
        weights = {key: 100 * (self.damage(_plus(totals, key)) - here) / here for key in keys}
        return {key: weight for key, weight in weights.items() if weight > 0}

    def ap_values(self, totals, high=None):
        """{AP total: 100 x log(turn at that AP / turn at totals)}, from 0 AP to the AP cap."""
        high = OUT_OF_COMBAT_CAPS['AP'] if high is None else high
        damages = {}
        for ap in range(high + 1):
            moved = collections.Counter(totals)
            moved['ap'] = ap
            damages[ap] = self.damage(moved)
        here = self.damage(totals)
        reference = here if here > 0 else max(damages.values())
        if reference <= 0:
            return {ap: 0.0 for ap in damages}
        return {ap: 100 * math.log(damage / reference) if damage > 0 else NO_DAMAGE
                for ap, damage in damages.items()}


class RoleTurns:
    """The turn models a wakfu_value.Role is valued on, and the scales of its stat components.

    models: {'damage' (or 'melee' and 'distance' for a mixed reach), 'heal', 'armor' (the
    armor that reaches allies), 'self_armor' (the armor that reaches the caster), 'placement',
    'hindrance': TurnModel}. scales: {stat key: scale}, see wakfu_value.stat_scales. It
    stands in for a TurnModel in wakfu_value.solve: damage() is the role's damage component
    and ap_values() prices every AP total by the whole value. aura: the class's.
    """

    def __init__(self, role, level, models, scales=None, aura=None):
        self.aura = aura
        self.role = role
        self.level = level
        self.models = dict(models)
        self.scales = dict(scales or {})

    def damage(self, totals):
        """The damage component of the role; 1 for a role with no damage share."""
        if 'damage' not in self.role.shares:
            return 1.0
        return wakfu_value.damage_worth(self.role, totals, self.models)

    def ap_values(self, totals, high=None):
        """{AP total: 100 x the value gained at that AP over the value at totals}."""
        high = OUT_OF_COMBAT_CAPS['AP'] if high is None else high
        worth = {}
        for ap in range(high + 1):
            moved = collections.Counter(totals)
            moved['ap'] = ap
            worth[ap] = wakfu_value.value(self.role, self.level, moved, self)
        here = wakfu_value.value(self.role, self.level, totals, self)
        finite = [one for one in worth.values() if one > -math.inf]
        if here == -math.inf:
            here = max(finite, default=0.0)
        if not finite:
            return {ap: 0.0 for ap in worth}
        return {ap: 100 * (one - here) if one > -math.inf else NO_DAMAGE
                for ap, one in worth.items()}


def reaches_of(role):
    """The reaches a role's damage is counted at, both for a mixed one."""
    return ('melee', 'distance') if role.reach == 'mixed' else (role.reach,)


def held_conditions(role, reach, aura):
    """The conditions a turn of a role counts at a reach: berserk and the class's aura."""
    held = (BERSERK,) if getattr(role, 'berserk', False) else ()
    if aura is not None and rule('targets_in_the_aura').get(reach):
        held += (AURA,)
    return held


def set_turn(spells, role, totals, level, aura=None, class_mechanics=(), conditions=(),
             orientation='front', **limits):
    """The best damage turn of a set, the one the search values and every page shows.

    totals: those of the fight, with the passives of the deck counted in them. spells, aura
    and class_mechanics: of the class, from SpellBook. conditions: keys held besides the
    role's. limits: limits and slots of best_turn, those of the client when they are not
    given. A mixed reach gives the better of the two."""
    limits = dict(game_limits(level), **limits)
    return max((best_turn(spells, role._replace(reach=reach), totals,
                          held_conditions(role, reach, aura) + tuple(conditions), orientation,
                          class_mechanics=class_mechanics, aura=aura, **limits)
                for reach in reaches_of(role)), key=lambda found: found.damage)


def role_turns(book, class_id, level, role, scales=None):
    """RoleTurns of a class for a role: a damage model per reach, a model for each family the
    role shares in, with the armor that reaches allies as 'armor', and 'self_armor', the armor
    that reaches the caster, when the role has a life share."""
    aura = book.aura(class_id)
    limited = game_limits(level)

    def held(reach):
        return held_conditions(role, reach, aura)

    spells = book.spells(class_id, level)
    models = {}
    if 'damage' in role.shares:
        for reach in reaches_of(role):
            models['damage' if role.reach != 'mixed' else reach] = TurnModel(
                spells, role._replace(reach=reach), conditions=held(reach), aura=aura,
                **limited)
    side = role._replace(reach='distance') if role.reach == 'mixed' else role
    for family in wakfu_family.FAMILIES:
        if family == 'armor':
            spells = book.family_spells(class_id, level, family)
            for name, share, recipient in (('self_armor', 'life', 'caster'),
                                           ('armor', 'armor', 'allies')):
                if share in role.shares:
                    models[name] = TurnModel(spells, side, family,
                                             conditions=held(side.reach),
                                             recipient=recipient, aura=aura, **limited)
        elif family in role.shares:
            models[family] = TurnModel(
                book.family_spells(class_id, level, family), side, family,
                conditions=held(side.reach), aura=aura, **limited)
    return RoleTurns(role, level, models, scales, aura)


def describe(condition):
    """English label of a condition key; an unnamed one is Ankama's French heading."""
    if condition.startswith(NOT) and condition[len(NOT):] in LABELS:
        return 'unless ' + LABELS[condition[len(NOT):]]
    return LABELS.get(condition, condition)
