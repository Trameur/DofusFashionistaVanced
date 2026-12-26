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

"""What the lists and the public pages show of a Wakfu build: class, role, picture, gallery card."""

import contextlib
import functools
import re

from django.conf import settings
from django.urls import reverse
from django.utils import translation

from chardata import wakfu_build_options, wakfu_solution
from chardata import wakfu_encyclopedia_data as data
from chardata.encoded_char_id import encode_char_id
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
from chardata.wakfu_game_text import TextSource
from chardata.wakfu_guide_tables import number
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from fashionistapulp.wakfu_slots import SOLVED_SLOTS
from static_s3.templatetags.static_s3 import static

GAME = data.GAME_VERSION
CARD_STATS = ('hp', 'ap', 'mp', 'wp', 'range')


def is_wakfu(char):
    return getattr(char, 'game_version', None) == GAME


@functools.lru_cache(maxsize=8)
def _breed_names(_stamp, language):
    with contextlib.closing(data.connect()) as conn:
        source = TextSource(conn, language)
        return {breed: (source.breed_name(breed) or '').strip()
                for breed in get_structure(GAME).get_breed_names()}


def class_names(language=None):
    """{breed id: name}, English in a language the client has no text for."""
    return _breed_names(data._stamp(), language or get_supported_language())


def class_id(char_class):
    """The breed id of Char.char_class, the English name of the client."""
    return next((breed for breed, name in class_names('en').items() if name == char_class), None)


def class_label(char_class):
    return class_names().get(class_id(char_class)) or char_class or ''


def class_picture(char_class):
    breed = class_id(char_class)
    return static('chardata/classes/wakfu/portrait80/%d.webp' % (breed * 10)) if breed else ''


@functools.lru_cache(maxsize=2)
def _every_class_label(stamp):
    found = set()
    for language, _name in settings.LANGUAGES:
        found.update(_breed_names(stamp, language).values())
        with translation.override(language):
            found.update(str(label) for label in LOCALIZED_CHARACTER_CLASSES.values())
    return frozenset(found)


def shown_level(char):
    """The level its set was made for, as the result page says it, else the one asked for."""
    if hasattr(char, '_gallery_level'):
        return char._gallery_level
    stored = wakfu_solution.read(char)
    return char.level if stored is None else stored.level


@functools.lru_cache(maxsize=1)
def _class_and_level():
    from chardata.projects_view import COPY_SUFFIXES
    return re.compile(r'(?P<label>.+?) \d{1,3}(?P<copies>(%s)*)' % '|'.join(COPY_SUFFIXES.values()))


def _copies_in_made_up(name):
    """The copy words after a class and a level, None for a name the site did not make up."""
    from chardata.build_name import is_placeholder
    if is_placeholder(name):
        return ''
    made_up = _class_and_level().fullmatch(name.strip())
    if made_up is None or made_up.group('label') not in _every_class_label(data._stamp()):
        return None
    return made_up.group('copies')


def renamed(name, char_class, level):
    """The name for a build of that class and level: one the site made up follows them."""
    copies = _copies_in_made_up(name)
    return name if copies is None else '%s %s%s' % (class_label(char_class), level, copies)


def display_name(char):
    """The name of the build; one the site made up is its class and level, in the page's language."""
    name = getattr(char, 'name', '') or ''
    copies = _copies_in_made_up(name)
    if copies is None:
        return name
    copies = (' ' + translation.pgettext('build name', 'copy')) * len(copies.split())
    return '%s %s%s' % (class_label(char.char_class), shown_level(char), copies)


def role(char):
    """The key of the role its set was made for, else of the one asked for, else None."""
    if hasattr(char, '_gallery_role'):
        return char._gallery_role
    stored = wakfu_solution.read(char)
    if stored is not None:
        return stored.preset
    choices = wakfu_build_options.read(char)
    return choices.preset if choices else None


def role_label(char):
    from chardata.wakfu_solution_page import role_label as label
    preset = role(char)
    return label(preset) if preset else ''


def shared_page(char, page='solution_linked'):
    """The address of a shared build in the language being read, not its canonical one."""
    from chardata.solution_view import _shared_build_slug
    return reverse('wakfu:' + page, args=(_shared_build_slug(char), encode_char_id(char.pk)))


def worn_ids(char):
    """The ids of the pieces worn, slot by slot, those the database lost left out."""
    stored = wakfu_solution.read(char)
    if stored is None:
        return []
    structure = get_structure(GAME)
    held = [stored.item_per_slot.get(position) for position in SOLVED_SLOTS]
    return [ident for ident in held if ident is not None and structure.get_item_by_id(ident)]


def filter_facts(char):
    """The two fields of gallery_facts the gallery filters on, without building the card."""
    stored = wakfu_solution.read(char)
    if stored is None:
        return {'is_invalid': False}
    structure = get_structure(GAME)
    held = [stored.item_per_slot.get(position) for position in SOLVED_SLOTS]
    return {'role': stored.preset, 'level': stored.level,
            'is_invalid': any(getattr(structure.get_item_by_id(ident), 'removed', True)
                              for ident in held if ident is not None)}


def gallery_facts(char):
    """The fields of the gallery card a Wakfu build has; None when its page cannot open."""
    from chardata import wakfu_solution_page as page
    from chardata.wakfu_enchant import edited_solution
    from chardata.wakfu_encyclopedia_view import _picture
    stored = wakfu_solution.read(char)
    if stored is None:
        return None
    structure = get_structure(GAME)
    with contextlib.closing(data.connect()) as conn:
        held = page._Page(conn, structure, edited_solution(structure, char, stored),
                          get_supported_language())
        worn = [(position, stored.item_per_slot.get(position)) for position in SOLVED_SLOTS]
        gone = any(ident is not None and ident not in held.pieces for _position, ident in worn)
        worth = [(key, held.number(key, True)) for key in CARD_STATS]
        stats = [{'key': key, 'label': held.label(key)[0], 'value': number(value, held.language),
                  'icon_url': None, 'worded': True} for key, value in worth if value]
        return {
            'has_missing_items': gone, 'has_outdated_slots': gone, 'is_invalid': gone,
            'preview_items': [
                {'slot': position, 'name': held.pieces[ident].name,
                 'image_url': _picture(held.pieces[ident].name, held.pieces[ident].gfx)[0]}
                for position, ident in worn if ident in held.pieces],
            'compact_stats': stats, 'stats_in_fight': True,
            'role': stored.preset,
            'level': stored.level,
        }
