# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu landing page."""

import contextlib

from chardata import wakfu_build_options, wakfu_encyclopedia_data
from chardata.home_view import get_featured_builds
from chardata.util import set_response
from chardata.wakfu_create_view import class_tiles, element_pills
from chardata.wakfu_game_text import TextSource
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language

GAME = 'wakfu'


def home(request):
    structure = get_structure(GAME)
    with contextlib.closing(wakfu_encyclopedia_data.connect()) as conn:
        classes = class_tiles(structure, TextSource(conn, get_supported_language()))
    return set_response(request, 'chardata/wakfu/home.html', {
        'home': True, 'classes': classes, 'elements': element_pills(),
        'top_level': wakfu_build_options.top_level(structure),
        'featured_builds': get_featured_builds(request, GAME)})
