# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A link to a build of our own site pasted alone in the Wakfu import: the file of that build."""

import collections
import json

from django.utils.translation import gettext

from chardata import fashionista_build, fashionista_link_import, text_build_view, wakfu_build_file
from chardata.dofusbook_import import ImportError_
from chardata.served_versions import served_versions
from chardata.wakfu_outside_form import OutsideError

NOT_A_BUILD = 'own_page'

# private: whether only its owner can open the build
OwnFile = collections.namedtuple('OwnFile', 'text private', defaults=(False,))


def file_of(text, request):
    """The OwnFile of the build a lone link to our site shows, None for any other text.

    FormatError when the visitor may not read that build, or when there is none."""
    link = text.strip('<>')
    if len(link.split()) != 1:
        return None
    kind = fashionista_link_import.parse_link(link)
    if kind is None:
        return None
    if kind[0] == 'home':
        raise OutsideError(NOT_A_BUILD, gettext(
            'This link opens a page of our site, not a build. Open the build, share it, then '
            'copy its share link here.'))
    if kind[0] == 'data':
        return OwnFile(fashionista_build.decode_link_data(kind[1]))
    try:
        char = fashionista_link_import._char(kind, request, served_versions())
    except ImportError_ as error:
        raise OutsideError(error.reason, str(
            text_build_view._raisons_du_lien()[error.reason])) from None
    if char.game_version != wakfu_build_file.GAME:
        return OwnFile(json.dumps({'format': wakfu_build_file.FORMAT, 'game': char.game_version,
                                   'version': wakfu_build_file.FORMAT_VERSION}))
    payload = wakfu_build_file.export_build(char)
    if payload is None:
        raise OutsideError('empty', str(text_build_view._raisons_du_lien()['empty']))
    return OwnFile(json.dumps(payload), private=not char.link_shared)
