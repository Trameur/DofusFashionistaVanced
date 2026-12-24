# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django import template
from django.utils import translation

from chardata.wakfu_guide_tables import number

register = template.Library()


@register.filter
def figure(value):
    """A number of a Wakfu page with the thousands and decimal marks of the reader's language."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    language = (translation.get_language() or 'en').split('-')[0]
    return number(value, language, 0 if value == int(value) else 2)
