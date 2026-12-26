# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu build written in words, as a WakForge code or as a deck code of the game.

Every word ends in the Draft: read, or left out with the reason the page shows."""

import json
import re

from django.utils.translation import gettext

from chardata import fashionista_link_import
from chardata import wakfu_forge_code as forge
from chardata import wakfu_text_names as names
from chardata.fashionista_build import json_text
from chardata.wakfu_draft import Draft, Piece
from chardata.wakfu_spells_data import index as spell_index
from fashionistapulp import wakfu_sublimations
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_slots import SOLVED_SLOTS

MAX_LINES = 200
MAX_LINE = 600
MAX_BUILDS = 100
MAX_PIECES = 60
MAX_WORDS = 2000
SUGGESTED = 8
COMMON_WORD = 6

_LINK = re.compile(r'(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|org|fr|io|gg)/\S*', re.I)
_SITES = (('zenithwakfu', 'Zenith'), ('wakfuli', 'Wakfuli'))
_DECK = re.compile(r'(?<![\d:-])(?:\d+:)?\d+(?:-\d+){5,}(?![\d:-])')
_POINTS = re.compile(r'(?<![\d:-])\d+:\d+(?:-\d+:\d+)+(?![\d:-])')
_BREAK = re.compile(r'[,;|/:()\[\]=>+\t•*]|\s[-\u2013\u2014]\s')
_JOINED_LEVEL = re.compile(r'^(lvl|lv|level|niv|niveau|nivel|nv|n)(\d{1,3})$')
_TIMES = re.compile(r'^(?:x([1-4])|([1-4])x)$')
_ORDER = (names.ITEM, names.SUBLIMATION, names.RUNE, names.SPELL, names.CLASS, names.RARITY,
          names.ELEMENT, names.LEVEL, names.HEADING, names.LABEL)
# The words that say nothing by themselves about the line around them
_AROUND = {names.RARITY, names.ELEMENT, names.LEVEL, names.LABEL, names.HEADING, names.CLASS}
_LEADING = {names.LEVEL, names.LABEL, names.HEADING}


class _Line:
    """One line, read from its first word to its last."""

    def __init__(self, reader, text):
        self.reader, self.text, self.draft = reader, text, reader.draft
        self.words = names.words(text)
        self.last = None
        self.item = None
        # Written before the name they go with: (value, place in the line)
        self.rarity = self.times = None
        self.colour = None
        self.lost = []
        self.found = False
        self.lead = None

    def names_at(self, at):
        """(number of words, {kind: ids}) of the longest name that starts there."""
        book = self.reader.book
        most = min(book.longest.get(self.words[at][0], 0), len(self.words) - at)
        for size in range(most, 0, -1):
            kinds = book.names.get(tuple(one[0] for one in self.words[at:at + size]))
            if kinds:
                return size, kinds
        return 0, {}

    def breaks_after(self, at):
        following = self.words[at + 1][1] if at + 1 < len(self.words) else len(self.text)
        return at + 1 == len(self.words) or bool(
            _BREAK.search(self.text[self.words[at][2]:following]))

    def stands_alone(self, at, size, rune=False):
        """Whether nothing but levels, rarities and small words shares its part of the line."""
        first, last = at, at + size - 1
        while first and not _BREAK.search(
                self.text[self.words[first - 1][2]:self.words[first][1]]):
            first -= 1
        while last + 1 < len(self.words) and not _BREAK.search(
                self.text[self.words[last][2]:self.words[last + 1][1]]):
            last += 1
        for place in (*range(first, at), *range(at + size, last + 1)):
            word = self.words[place][0]
            kinds = self.reader.book.names.get((word,), {})
            if not (word.isdigit() or _TIMES.match(word) or _JOINED_LEVEL.match(word)
                    or rune and (word == 'x' or word in names.COLOURS)
                    or kinds.keys() & _AROUND):
                return False
        return True

    def kind_of(self, at, size, kinds):
        """The kind a name is read as here, None for a word that only looks like one."""
        order = _ORDER
        if self.reader.section in kinds:
            order = (self.reader.section, *_ORDER)
        for kind in order:
            if kind not in kinds:
                continue
            if size > 1 or kind in _AROUND or kind == self.reader.section \
                    or self.stands_alone(at, size, kind == names.RUNE):
                return kind
            word = self.words[at][0]
            if kind == names.ITEM and len(word) > 5 and names.LABEL not in kinds \
                    and self.reader.book.items_with.get(word, 0) < COMMON_WORD:
                return kind
        return None

    def read(self):
        at = 0
        if (len(self.words) > 1 and re.match(r'^\s*\d+[.)]\s+', self.text)
                and names.ITEM in self.names_at(1)[1]):
            at = 1
        while at < len(self.words):
            word, start, end = self.words[at]
            read = self.rune_words(at, word)
            if read:
                at += read
                continue
            size, kinds = self.names_at(at)
            kind = self.kind_of(at, size, kinds) if size else None
            if not self.reader.room(self.text[start:], size or 1, kind == names.ITEM):
                break
            if kind is not None:
                self.at = at
                take = getattr(self, 'take_' + kind)
                reason = take(kinds[kind], self.text[start:self.words[at + size - 1][2]])
                if reason:
                    self.lose(at, size, reason)
                elif kind not in _LEADING:
                    self.lead = None
                elif self.lead is None:
                    self.lead = at
                at += size
                continue
            self.at = at
            if not self.number(at, word):
                self.lose(at, 1, gettext('We do not know what this number is for.')
                          if word.isdigit() else None)
            self.lead = None
            at += 1
        self.report()

    def rune_after(self, at):
        """Whether a rune is named next, behind nothing but its colour and small words."""
        for place in range(at, min(at + 5, len(self.words))):
            kinds = self.names_at(place)[1]
            if names.RUNE in kinds:
                return True
            word = self.words[place][0]
            if not (word == 'x' or word in names.COLOURS
                    or kinds.keys() & {names.HEADING, names.LABEL}):
                return False
        return False

    def rune_words(self, at, word):
        """How many words are a colour, or the x of a count, around the name of a rune."""
        colour, after_rune = names.COLOURS.get(word), self.last == names.RUNE
        if after_rune and word.isdigit() and self.breaks_after(at - 1) \
                and at + 1 < len(self.words) and self.words[at + 1][0] in names.COLOURS \
                and not self.rune_after(at + 1):
            self.lose(at, 2, gettext('We do not know what this goes with.'))
            return 2
        if not (colour or word == 'x') or not self.item_held() or self.names_at(at)[0] > 1:
            return 0
        if self.rune_after(at + 1) and not (colour and after_rune and self.breaks_after(at)):
            self.colour = colour or self.colour
        elif colour and after_rune:
            self.colour_runes(colour)
        else:
            return 0
        return 1

    def colour_runes(self, colour):
        runes = self.item_held().runes
        for at in range(len(runes) - self.count, len(runes)):
            runes[at] = (colour, *runes[at][1:])

    def lose(self, at, size, reason=None):
        first = at if self.lead is None else self.lead
        start, end = self.words[first][1], self.words[at + size - 1][2]
        if self.lost and self.lost[-1][1] == first and self.lost[-1][3] == reason:
            start = self.lost.pop()[0]
        self.lost.append((start, at + size, end, reason))
        self.lead = None

    def number(self, at, word):
        times = _TIMES.match(word)
        if times:
            count = int(times.group(1) or times.group(2))
            if self.last == names.RUNE and (self.breaks_after(at) or not (
                    self.breaks_after(at - 1) and self.rune_after(at + 1))):
                return self.repeat(count)
            self.times = (count, at)
            return True
        joined = _JOINED_LEVEL.match(word)
        if joined:
            return self.level(int(joined.group(2)))
        if not word.isdigit() or len(word) > 3:
            return False
        value = int(word)
        if (value in range(1, 5) and self.item_held()
                and not (self.last == names.RUNE and self.breaks_after(at))
                and not (at and names.LEVEL in self.names_at(at - 1)[1])
                and self.rune_after(at + 1)):
            self.times = (value, at)
            return True
        return self.level(value)

    def level(self, value):
        if self.last == names.RUNE:
            runes = self.item_held().runes
            if not 1 <= value <= self.reader.top_tier:
                return False
            for at in range(len(runes) - self.count, len(runes)):
                runes[at] = (*runes[at][:2], value)
            return True
        if self.item is not None:
            fitting = tuple(ident for ident in self.item.idents
                            if self.reader.item(ident).level == value)
            if fitting:
                self.item.idents = fitting
            elif value <= (getattr(self.reader.item(self.item.idents[0]), 'level_cap', None)
                           or 0):
                self.item.level = value
            else:
                return False
            return True
        if self.draft.level is not None or not 1 <= value <= self.reader.top_level:
            return False
        self.draft.level = value
        self.found = True
        return True

    def item_held(self):
        return self.item or (self.draft.pieces[-1] if self.draft.pieces else None)

    def repeat(self, count):
        runes = self.item_held().runes
        runes += [runes[-1]] * (count - self.count)
        self.count = max(count, self.count)
        return True

    def take_item(self, idents, _text):
        self.item = Piece(tuple(sorted(idents)), self.text.strip()[:120])
        self.draft.pieces.append(self.item)
        self.last, self.reader.section, self.found = names.ITEM, None, True
        if self.rarity is not None:
            (wanted, at), self.rarity = self.rarity, None
            reason = self.take_rarity(wanted, '')
            if reason:
                self.lose(at, 1, reason)
        return None

    def take_rune(self, idents, text):
        piece = self.item_held()
        if piece is None:
            self.draft.left.append((text, gettext(
                'We do not know which item holds it: write it after the name of an item.')))
        else:
            self.count = self.times[0] if self.times else 1
            piece.runes += [(self.colour, min(idents), None)] * self.count
            self.last = names.RUNE
        self.found, self.times, self.colour = True, None, None

    def take_sublimation(self, idents, text):
        self.found = True
        rows = wakfu_sublimations.load().SUBLIMATIONS
        kinds = {rows[one][2] for one in idents if one in rows}
        piece = self.item_held()
        if kinds & set(wakfu_sublimations.SPECIAL_KINDS):
            self.draft.specials.append(min(idents))
        elif piece is None:
            self.draft.left.append((text, gettext(
                'We do not know which item holds it: write it after the name of an item.')))
        elif piece.sublimations:
            self.draft.left.append((text, gettext('This item already holds a sublimation.')))
        else:
            piece.sublimations = tuple(sorted(idents))
        self.last = names.SUBLIMATION

    def take_spell(self, idents, text):
        self.draft.spells.append((tuple(sorted(idents)), text))
        self.last, self.found = names.SPELL, True

    def take_class(self, idents, _text):
        ident = min(idents)
        if self.draft.class_id not in (None, ident):
            return gettext('Another class is already read.')
        self.draft.class_id = ident
        self.found = True
        return None

    def take_rarity(self, idents, _text):
        if self.item is None:
            self.rarity = (idents, self.at)
            return None
        fitting = tuple(ident for ident in self.item.idents
                        if self.reader.item(ident).rarity in idents)
        if fitting:
            self.item.idents = fitting
            return None
        return gettext('This item does not exist in this rarity.')

    def take_element(self, idents, _text):
        held = self.item or self.draft
        held.elements = tuple(dict.fromkeys((*held.elements, *sorted(idents))))
        self.found = True

    def take_level(self, _idents, _text):
        """Says what the number after it is."""

    def take_heading(self, idents, _text):
        self.reader.section = min(idents)
        self.found = True

    def take_label(self, _idents, _text):
        """A small word, or the kind of item its name follows."""

    def report(self):
        self.lead = None
        for held in (self.rarity, self.times):
            if held is not None:
                self.lose(held[1], 1, gettext('We do not know what this goes with.'))
        if not self.found and self.text.strip() and not self.reader.stopped:
            reasons = [reason for *_place, reason in sorted(
                self.lost, key=lambda one: one[0])] or [None]
            self.lost = [(0, 0, len(self.text), None if None in reasons else reasons[0])]
        for start, _at, end, reason in sorted(self.lost, key=lambda one: one[0]):
            self.reader.leave(self.text[start:end], reason)


class _Reader:
    def __init__(self):
        self.draft = Draft()
        self.book = names.lexicon()
        self.structure = get_structure('wakfu')
        self.top_level = max(item.level for item in self.structure.get_available_items_list())
        self.top_tier = max(len(rune.costs) for rune in self.structure.shards.values())
        self.section = None
        self.suggested = 0
        self.spent = 0
        self.stopped = False

    def item(self, ident):
        return self.structure.get_item_by_id(ident)

    def room(self, text, words, item=False):
        """Whether a build may still hold that; else says once that the reading stops there."""
        if self.stopped:
            return False
        self.spent += words
        if self.spent > MAX_WORDS or item and len(self.draft.pieces) == MAX_PIECES:
            self.stopped = True
            self.draft.left.append((text.strip()[:120], gettext(
                'This is more than one build can hold: this and all that follows is not read.')))
        return not self.stopped

    def leave(self, text, reason=None):
        near = None
        if reason is None and self.suggested < SUGGESTED:
            self.suggested += 1
            near = names.close_name(self.book, text)
        self.draft.left.append((text.strip()[:200], reason or (gettext(
            'No name of the game is written this way. The nearest one is %(name)s.')
            % {'name': near} if near else gettext('No name of the game is written this way.'))))

    def lines(self, text):
        lines = [one for one in text.splitlines() if one.strip()]
        for line in lines[:MAX_LINES]:
            text = self.codes(line[:MAX_LINE])
            if self.stopped:
                return
            _Line(self, text).read()
            if self.stopped:
                return
            if len(line) > MAX_LINE:
                self.draft.left.append((line[MAX_LINE:MAX_LINE + 120], gettext(
                    'This line is too long: write one item per line.')))
        for line in lines[MAX_LINES:MAX_LINES + 1]:
            self.draft.left.append((line[:120], gettext(
                'We stop at %(count)d lines: this one and those after it are not read.')
                % {'count': MAX_LINES}))

    def codes(self, line):
        """The line without its links and its codes, each read or left out by name."""
        for find, take in ((_LINK, self.link), (_POINTS, self.points), (_DECK, self.deck)):
            for found in find.findall(line):
                if not self.room(line, 1 + found.count('-')):
                    return ''
                take(found)
            line = find.sub(' ', line)
        return line

    def link(self, link):
        site = next((name for host, name in _SITES if host in link.lower()), None)
        if site:
            reason = gettext('We do not read links from %(site)s. Write the names of the items '
                             'here instead, one per line.') % {'site': site}
        elif 'wakforge' in link.lower():
            reason = gettext('This link does not hold the build. Copy the build code WakForge '
                             'shows on the page of the build.')
        elif fashionista_link_import.is_build_link(link):
            reason = gettext('This link is one of ours: paste it alone, without other words, and '
                             'its build is read.')
        else:
            reason = gettext('We do not read links. Write the names of the items here instead, '
                             'one per line.')
        self.draft.left.append((link[:200], reason))

    def points(self, code):
        for one in code.split('-'):
            ident, spent = map(int, one.split(':'))
            if ident in self.structure.aptitude_abilities:
                self.draft.aptitudes[ident] = spent
            else:
                self.draft.left.append((one, gettext(
                    'The game has no characteristic with this number.')))

    def deck(self, code):
        # A Bellaphone deck starts with the number of its stone
        self.spells([int(one) for one in code.rpartition(':')[2].split('-') if int(one)])

    def spells(self, idents):
        known = spell_index('en').spells
        for ident in idents:
            if ident in known:
                self.draft.spells.append(((ident,), str(ident)))
            else:
                self.draft.left.append((str(ident), gettext(
                    'The game has no spell with this number.')))

    def sheet(self, sheet):
        """A build WakForge wrote."""
        draft = self.draft
        draft.class_id, draft.level = sheet.breed, sheet.level
        draft.aptitudes = dict(sheet.aptitudes)
        if draft.aptitudes.pop(None, None):
            draft.left.append((gettext('Control and damage'), gettext(
                'The game no longer has this characteristic point.')))
        for slot in SOLVED_SLOTS:
            held = sheet.slots.get(slot)
            if held is None:
                continue
            if held.item is None or self.item(held.item) is None:
                draft.left.append((str(held.item or slot), gettext(
                    'We hold no equipment with this number.') if held.item else gettext(
                    'Runes or a sublimation without an item.')))
                continue
            draft.pieces.append(Piece((held.item,), '', slot, None, held.elements,
                                      list(held.runes),
                                      (held.sublimation,) if held.sublimation else ()))
        draft.specials += [one for one in (sheet.epic, sheet.relic) if one]
        self.spells((*sheet.actives, *sheet.passives))


def writable(text):
    """The text with a mark in place of each lone surrogate, which no page or database can hold."""
    return text.encode('utf-8', 'replace').decode('utf-8')


def _characters(text):
    """[(name, code)] of the file WakForge downloads, None for another text."""
    text = json_text(text)
    if not text.startswith('{'):
        return None
    try:
        held = json.loads(text).get('characters')
    except (ValueError, RecursionError):
        return None
    if not isinstance(held, list):
        return None
    return [(writable(str(one.get('name') or '')), one['buildCode']) for one in held[:MAX_BUILDS]
            if isinstance(one, dict) and isinstance(one.get('buildCode'), str)]


def is_empty_forge_file(text):
    return _characters(text) == []


def is_file(text):
    """Whether a text is a file of ours, or meant to be one."""
    return json_text(text).startswith('{') and not _characters(text)


def read(text, build=0):
    """The Draft of a text; CodeError for a WakForge code that does not read back."""
    reader = _Reader()
    builds = _characters(text)
    if builds:
        build = build if 0 <= build < len(builds) else 0
        reader.draft.name = builds[build][0].strip()
        reader.draft.build = build
        if len(builds) > 1:
            reader.draft.builds = tuple(name for name, _code in builds)
        reader.sheet(forge.read(''.join(builds[build][1].split())))
        return reader.draft
    joined = ''.join(text.split()) if not text.isascii() else ''
    whole = forge.find(joined) if joined else None
    if whole and whole == joined:
        reader.sheet(forge.read(whole))
        return reader.draft
    code = forge.find(text)
    if code is None and whole:
        code, text = whole, ''
    if code:
        reader.sheet(forge.read(code))
        text = text.replace(code, ' ')
    reader.lines(text)
    return reader.draft
