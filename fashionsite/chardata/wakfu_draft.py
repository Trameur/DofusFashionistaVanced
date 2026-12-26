# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Fields parsed from Wakfu build text before validation."""

import dataclasses


@dataclasses.dataclass
class Piece:
    # Candidate item IDs may span rarities with the same name.
    idents: tuple
    # Original player text shown beside the parsed item.
    source: str = ''
    slot: str = None
    level: int = None
    elements: tuple = ()
    # [(socket colour or None, rune id, tier or None)]
    runes: list = dataclasses.field(default_factory=list)
    # Candidate sublimation IDs may span levels with the same name.
    sublimations: tuple = ()


@dataclasses.dataclass
class Draft:
    name: str = ''
    class_id: int = None
    level: int = None
    elements: tuple = ()
    pieces: list = dataclasses.field(default_factory=list)
    # Relic and epic sublimation IDs go on items of the matching rarity.
    specials: list = dataclasses.field(default_factory=list)
    aptitudes: dict = dataclasses.field(default_factory=dict)
    # Pairs of candidate spell IDs and original player text.
    spells: list = dataclasses.field(default_factory=list)
    # Pairs of skipped text and the reason it was skipped.
    left: list = dataclasses.field(default_factory=list)
    # Build names and the index of the selected build in a multi-build file.
    builds: tuple = ()
    build: int = 0

    def is_empty(self):
        return not (self.pieces or self.specials or self.aptitudes or self.spells
                    or self.class_id)
