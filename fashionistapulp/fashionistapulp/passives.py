# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spell passives items and set bonuses grant, read from the {{spell}} token that heads their lines."""

import re

PASSIVE_HEADER = re.compile(r'^\{\{spell,(\d+),\d+::([^}]*)\}\}\s*:')


class PassiveSources:

    def __init__(self, spell_id):
        self.spell_id = spell_id
        self.names = {}
        self.items = []
        # [(set id, fewest pieces that grant it)]
        self.sets = []

    def name(self, language):
        return self.names.get(language) or self.names.get('en') or str(self.spell_id)


def passives_in_lines(lines_by_language):
    """{spell id: {language: name}} of the passives the lines open with."""
    found = {}
    for language, lines in (lines_by_language or {}).items():
        for line in lines or ():
            match = PASSIVE_HEADER.match(line) if isinstance(line, str) else None
            if match:
                found.setdefault(int(match.group(1)), {})[language] = match.group(2).strip()
    return found


def read_passive_sources(items, sets):
    """{spell id: PassiveSources} of the given items and sets."""
    sources = {}

    def entry(spell_id, names):
        passive = sources.setdefault(spell_id, PassiveSources(spell_id))
        for language, name in names.items():
            passive.names.setdefault(language, name)
        return passive

    for item in items:
        for spell_id, names in passives_in_lines(item.localized_extras).items():
            entry(spell_id, names).items.append(item.id)
    for item_set in sets:
        fewest = {}
        for pieces, by_language in sorted(item_set.localized_extras.items()):
            for spell_id, names in passives_in_lines(by_language).items():
                fewest.setdefault(spell_id, (pieces, names))
        for spell_id, (pieces, names) in fewest.items():
            entry(spell_id, names).sets.append((item_set.id, pieces))
    return sources
