# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The form under a build brought from another tool: what was read, what was not and why, and
what the player still has to say."""

import contextlib
import hashlib

from django.utils.translation import gettext

from chardata import (wakfu_build_options, wakfu_create_view, wakfu_encyclopedia_data,
                      wakfu_forge_code, wakfu_outside_build, wakfu_text_build)
from chardata.fashionista_build import FormatError
from chardata.util import safe_int
from chardata.wakfu_game_text import TextSource
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language

GAME = wakfu_outside_build.GAME
BAD_CODE, NOTHING_READ = 'forge_code', 'nothing_read'


class OutsideError(FormatError):
    """A text with no build in it; text is the sentence shown, left the lines not read."""

    def __init__(self, reason, text, left=()):
        super().__init__(reason)
        self.text = text
        self.left = left


def _other_build(post, build):
    """Whether the player picked another build of the file than the one the form was about."""
    return post.get('answered') == '1' and safe_int(post.get('shown_build'), 0) != build


def _answers(post, draft):
    if post.get('answered') != '1' or _other_build(post, draft.build):
        return wakfu_outside_build.Answers()
    preset = None
    if post.get('role'):
        with contextlib.suppress(wakfu_build_options.WakfuChoiceError):
            preset = wakfu_build_options.preset_of(
                post['role'], post.get('reach'), post.get('target') or 'single')
    return wakfu_outside_build.Answers(
        class_id=safe_int(post.get('class'), None),
        level=safe_int(post.get('level'), 0), preset=preset,
        elements=tuple(key for key, _label in wakfu_create_view.ELEMENTS
                       if key in post.getlist('element')),
        picks={number: safe_int(post.get('pick_%d' % number), None)
               for number in range(len(draft.pieces))})


def read(text, post):
    """The Outcome of a text and of the answers sent with it; OutsideError without a build."""
    try:
        draft = wakfu_text_build.read(text, safe_int(post.get('build'), 0))
    except wakfu_forge_code.CodeError:
        raise OutsideError(BAD_CODE, gettext(
            'This build code does not read back: copy it again, whole.')) from None
    if draft.is_empty():
        raise OutsideError(NOTHING_READ, gettext(
            'We found no item, no spell and no class of the game in this text.'), draft.left)
    outcome = wakfu_outside_build.assemble(draft, _answers(post, draft))
    outcome.builds, outcome.build = draft.builds, draft.build
    return outcome


def seen(outcome):
    """Names the list of lines left out: a build is made only when the player saw this one."""
    text = '\n'.join('%s|%s' % one for one in outcome.left)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]


def context(outcome, post):
    structure = get_structure(GAME)
    choices = outcome.reading.choices
    damage = choices.role == 'damage'
    with contextlib.closing(wakfu_encyclopedia_data.connect()) as conn:
        classes = wakfu_create_view.class_tiles(
            structure, TextSource(conn, get_supported_language()), outcome.class_id)
    return {
        'classes': sorted(classes, key=lambda one: one['name']), 'has_class': bool(choices.preset),
        'level': outcome.level or None, 'top_level': wakfu_build_options.top_level(structure),
        'roles': wakfu_create_view._pills(wakfu_create_view.ROLES, choices.role),
        'reaches': wakfu_create_view._pills(wakfu_create_view.REACHES,
                                            choices.reach if damage else None),
        'targets': wakfu_create_view._pills(wakfu_create_view.TARGETS,
                                            choices.target if damage else 'single'),
        'elements': wakfu_create_view.element_pills(choices.elements),
        'builds': [{'key': at, 'label': name or '%d' % (at + 1), 'checked': at == outcome.build}
                   for at, name in enumerate(outcome.builds)],
        'build': outcome.build,
        'picks': outcome.picks, 'rows': outcome.rows, 'aptitudes': outcome.aptitudes,
        'points_title': outcome.points_title, 'sublimations': outcome.sublimations,
        'actives': outcome.actives, 'passives': outcome.passives, 'left': outcome.left,
        'notes': outcome.notes, 'seen': seen(outcome),
        'other_build': _other_build(post, outcome.build),
        'moved': post.get('confirm') == '1' and post.get('seen') != seen(outcome),
    }
