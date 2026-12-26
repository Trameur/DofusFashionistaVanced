# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Translate stat labels for each game version."""
from django import template
from django.utils.translation import gettext

from chardata.translation_util import localized_stat_name

register = template.Library()


@register.simple_tag
def stat_name(name, game_version=None):
    return localized_stat_name(name, game_version)


@register.simple_tag
def percent_of_stat_name(name, game_version=None):
    """Use Retro's percent damage label as the whole suffix when it replaces Power."""
    localized = localized_stat_name(name, game_version)
    if str(localized) == gettext(name):
        return '%% %s' % localized
    return ' %s' % localized
