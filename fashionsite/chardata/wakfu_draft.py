# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

import dataclasses


@dataclasses.dataclass
class Piece:
    # Candidate item ids may span rarities with the same name
    idents: tuple
    # Original player text shown beside the parsed item.
    source: str = ''
    slot: str = None
    level: int = None
    elements: tuple = ()
    # [(socket colour or None, rune id, tier or None)]
    runes: list = dataclasses.field(default_factory=list)
    # Candidate sublimation ids may span levels with the same name
    sublimations: tuple = ()


@dataclasses.dataclass
class Draft:
    name: str = ''
    class_id: int = None
    level: int = None
    elements: tuple = ()
    pieces: list = dataclasses.field(default_factory=list)
    # Relic and epic sublimations go on items of the matching rarity
    specials: list = dataclasses.field(default_factory=list)
    aptitudes: dict = dataclasses.field(default_factory=dict)
    # (candidate spell ids, original text) pairs
    spells: list = dataclasses.field(default_factory=list)
    # (skipped text, reason) pairs
    left: list = dataclasses.field(default_factory=list)
    # (build names, index of the selected build) of a multi-build file
    builds: tuple = ()
    build: int = 0

    def is_empty(self):
        return not (self.pieces or self.specials or self.aptitudes or self.spells
                    or self.class_id)
