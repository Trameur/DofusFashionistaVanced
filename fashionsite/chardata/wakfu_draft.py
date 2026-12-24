# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""What the readers of a Wakfu build find in a text, before any rule of the game is checked."""

import dataclasses


@dataclasses.dataclass
class Piece:
    # Item ids the words can name: one name is often worn by several rarities
    idents: tuple
    # What the player wrote, shown beside what was read
    source: str = ''
    slot: str = None
    level: int = None
    elements: tuple = ()
    # [(socket colour or None, rune id, tier or None)]
    runes: list = dataclasses.field(default_factory=list)
    # Sublimation ids the words can name: one name has several levels
    sublimations: tuple = ()


@dataclasses.dataclass
class Draft:
    name: str = ''
    class_id: int = None
    level: int = None
    elements: tuple = ()
    pieces: list = dataclasses.field(default_factory=list)
    # Ids of relic and epic sublimations: the piece of their rarity holds them
    specials: list = dataclasses.field(default_factory=list)
    aptitudes: dict = dataclasses.field(default_factory=dict)
    # [(spell ids the words can name, what the player wrote)]
    spells: list = dataclasses.field(default_factory=list)
    # [(what was written, why it is left out)]
    left: list = dataclasses.field(default_factory=list)
    # The builds a file holds, by name, when there are several, and the one read
    builds: tuple = ()
    build: int = 0

    def is_empty(self):
        return not (self.pieces or self.specials or self.aptitudes or self.spells
                    or self.class_id)
