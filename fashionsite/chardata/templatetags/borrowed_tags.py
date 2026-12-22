# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django import template

from chardata.borrowed_data import lender
from chardata.readable_versions import native_name

register = template.Library()


@register.simple_tag(takes_context=True)
def borrowed_from(context, kind):
    """The name of the live game a beta page takes this kind of data from, empty when it has its own."""
    live = lender(context.get('current_game_version', 'dofus3'), kind)
    return native_name(live) if live else ''
