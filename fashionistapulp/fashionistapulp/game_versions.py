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

"""The game versions the site serves, and where their data lives."""


class GameVersion:
    """One playable game, and where its data lives."""

    def __init__(self, key, label, db_file, dump_file, prefix=None,
                 seo_word='', experimental=False, dofus=True,
                 rings_can_double=True, temporix=False,
                 weapon_element_rate=0.85, element_potion_heals=True,
                 extra_slot_types=(), family=None, exo_per_item=False,
                 channel='main', steps_aside=False):
        self.key = key
        self.label = label
        self.db_file = db_file
        self.dump_file = dump_file
        # '' for the default version, which lives at the site root.
        self.prefix = key if prefix is None else prefix
        self.seo_word = seo_word
        # Experimental: built by the pipeline, hidden from readers
        self.experimental = experimental
        # Wakfu is not a Dofus version: other stats, other slots, other rules.
        self.dofus = dofus
        # Two copies of one setless ring: Dofus 2 and 3 yes, Retro no
        self.rings_can_double = rings_can_double
        # TemporiX mode: shiny pieces, no AP, MP, Range or summon cap (temporix.py)
        self.temporix = temporix
        # Weapon element potion: share of a neutral line kept, and if heals turn too
        self.weapon_element_rate = weapon_element_rate
        self.element_potion_heals = element_potion_heals
        # Slot types beyond the shared sixteen slots (dofus_constants.EXTRA_TYPE_NAMES)
        self.extra_slot_types = tuple(extra_slot_types)
        # Versions of one family share their catalogue: a build moves between them
        self.family = family or key
        # Retro: one exo per forgeable piece, no build limit
        self.exo_per_item = exo_per_item
        self.channel = channel
        # A beta that leaves the menus and search engines to its live game unless its data is ahead
        self.steps_aside = steps_aside

    @property
    def game_name(self):
        """The name players give the game: 'Dofus 3', 'Dofus 3 Beta', 'Wakfu'."""
        return 'Dofus %s' % self.seo_word if self.dofus and self.seo_word else self.label

    def __repr__(self):
        return '<GameVersion %s>' % self.key


GAME_VERSIONS = {
    version.key: version for version in (
        GameVersion('dofus3', 'Dofus 3', 'items.db', 'item_db_dumped.dump',
                    prefix='', seo_word='3',
                    weapon_element_rate=1.0, element_potion_heals=False,
                    family='dofus3'),
        GameVersion('beta', 'Beta', 'items_beta.db',
                    'item_db_dumped_beta.dump', seo_word='3 Beta',
                    weapon_element_rate=1.0, element_potion_heals=False,
                    family='dofus3', channel='beta'),
        GameVersion('dofus2', 'Dofus 2', 'items_dofus2.db',
                    'item_db_dumped_dofus2.dump', seo_word='2'),
        GameVersion('touch', 'Touch', 'items_touch.db',
                    'item_db_dumped_touch.dump', seo_word='Touch',
                    temporix=True, extra_slot_types=('Emblem',)),
        GameVersion('touchbeta', 'Touch Beta', 'items_touchbeta.db',
                    'item_db_dumped_touchbeta.dump', seo_word='Touch Beta',
                    temporix=True,
                    extra_slot_types=('Emblem',), family='touch',
                    channel='beta', steps_aside=True),
        GameVersion('retro', 'Retro', 'items_retro.db',
                    'item_db_dumped_retro.dump', seo_word='Retro',
                    rings_can_double=False, exo_per_item=True),
        GameVersion('retrobeta', 'Retro Beta', 'items_retrobeta.db',
                    'item_db_dumped_retrobeta.dump', seo_word='Retro Beta',
                    rings_can_double=False,
                    exo_per_item=True, family='retro', channel='beta',
                    steps_aside=True),
        # Nothing may link to Wakfu yet; doubled rings unknown there, so one copy
        GameVersion('wakfu', 'Wakfu', 'items_wakfu.db',
                    'item_db_dumped_wakfu.dump', seo_word='Wakfu',
                    experimental=True, dofus=False, rings_can_double=False),
    )
}

DEFAULT_VERSION = 'dofus3'

VERSION_ORDER = ('dofus3', 'beta', 'dofus2', 'touch', 'touchbeta', 'retro',
                 'retrobeta', 'wakfu')

SWITCHER_FAMILY_ORDER = ('dofus3', 'touch', 'retro', 'dofus2', 'wakfu')


def get_game_version(key):
    """The version, or KeyError naming what was asked for."""
    try:
        return GAME_VERSIONS[key]
    except KeyError:
        raise KeyError('unknown game version %r, known: %s'
                       % (key, ', '.join(sorted(GAME_VERSIONS))))


def version_keys(include_experimental=False):
    """Every version, in registry order."""
    return [key for key in VERSION_ORDER
            if include_experimental or not GAME_VERSIONS[key].experimental]


def prefixed_reader_versions():
    """Reader-facing versions under a url prefix, all but the default."""
    return [key for key in version_keys() if key != DEFAULT_VERSION]


def dofus_versions():
    """The versions that are Dofus, for rules that assume Dofus."""
    return [key for key in version_keys(include_experimental=True)
            if GAME_VERSIONS[key].dofus]


def sibling_versions(key):
    """The other reader-facing versions of this version's family, in page order."""
    try:
        family = GAME_VERSIONS[key].family
    except KeyError:
        return []
    return [other for other in version_keys()
            if other != key and GAME_VERSIONS[other].family == family]


def main_of(key):
    """The main version of the game this version belongs to."""
    return get_game_version(key).family


def main_game(key):
    """The main version whose rules this version follows; an unknown key stays itself."""
    return main_of(key) if key in GAME_VERSIONS else key


def is_dofus(key):
    """False for a game that is not a Dofus; an unknown key counts as one."""
    return key not in GAME_VERSIONS or GAME_VERSIONS[key].dofus


def is_beta(key):
    """True when this version is the beta channel of a game."""
    return get_game_version(key).channel == 'beta'


def family_members(key):
    """The reader-facing versions of this version's game, main version first."""
    main = main_of(key)
    members = [other for other in version_keys()
               if GAME_VERSIONS[other].family == main]
    return sorted(members, key=lambda other: other != main)


def switcher_games():
    """The reader-facing games in switcher order, as (main key, member keys)."""
    games = []
    for main in SWITCHER_FAMILY_ORDER:
        members = family_members(main) if main in version_keys() else []
        if members:
            games.append((main, members))
    return games


def switcher_order():
    """The reader-facing versions in the order pages list them: the switcher's games, each main version first."""
    return [key for _main, members in switcher_games() for key in members]


def reader_dofus_versions():
    """The Dofus versions readers can reach, in switcher order."""
    return [key for key in switcher_order() if GAME_VERSIONS[key].dofus]
