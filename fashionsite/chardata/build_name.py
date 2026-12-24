# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The name a build shows when its author gave none."""

import re

from django.conf import settings
from django.utils import translation
from django.utils.translation import gettext

_VIDE = re.compile(r'^\s*$')

# What a duplicate adds to the name, in the player's language
COPY_SUFFIXES = {'en': ' copy', 'fr': ' copie', 'es': ' copia', 'pt': ' cópia', 'de': ' Kopie'}

# What the page writes with no character name: spaces, the level, one suffix per duplicate
_ARTEFACT = re.compile(r'^\s+\d{1,3}(\s+(%s))*\s*$' % '|'.join(
    suffix.strip() for suffix in COPY_SUFFIXES.values()))

# Server default when the form lacks the field
_DEFAUT_DU_SERVEUR = 'NoName'


def is_placeholder(name):
    """Whether the page or the server made this name up."""
    name = name or ''
    return bool(_VIDE.match(name)
                or name.strip() == _DEFAUT_DU_SERVEUR
                or _ARTEFACT.match(name))


def fallback_name(char_class, level):
    """Class and level, in the reader's language."""
    from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
    classe = LOCALIZED_CHARACTER_CLASSES.get(char_class, char_class or '')
    niveau = '' if level is None else str(level)
    return ('%s %s' % (classe, niveau)).strip()


def named_by_the_site(char):
    """Whether the name is one the site proposed for this class and level, so a new level may replace it."""
    from chardata.projects_view import COPY_SUFFIXES
    name = (char.name or '').strip()
    for suffix in COPY_SUFFIXES.values():
        if name.endswith(suffix):
            name = name[:-len(suffix)]
            break
    if is_placeholder(char.name):
        return True
    proposed = {'%s %s' % ((char.char_name or '').strip(), char.level)}
    for language, _label in settings.LANGUAGES:
        with translation.override(language):
            proposed.add(fallback_name(char.char_class, char.level))
            proposed.add(quick_start_name(char.char_class, char.level))
    return name in proposed


def quick_start_name(char_class, level):
    from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
    return (gettext('Quick Start %(cls)s lvl %(lvl)s')
            % {'cls': LOCALIZED_CHARACTER_CLASSES.get(char_class, char_class), 'lvl': level})


def display_name(char):
    """The build name to show, never empty."""
    if char is None:
        return ''
    if getattr(char, 'game_version', None) == 'wakfu':
        from chardata.wakfu_builds import display_name as wakfu_name
        return wakfu_name(char)
    name = getattr(char, 'name', '') or ''
    if not is_placeholder(name):
        return name
    return fallback_name(getattr(char, 'char_class', ''),
                         getattr(char, 'level', None)) or name.strip()


def cleaned_at_creation(name, char_class, level):
    """The name to store for a new build."""
    if is_placeholder(name):
        return fallback_name(char_class, level)
    return name
