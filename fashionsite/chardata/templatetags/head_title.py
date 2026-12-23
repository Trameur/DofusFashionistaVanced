# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""{% head_title subject detail ... %}: a page title that gives up the brand, then its last details, before a results page cuts it."""
from html import unescape

from django import template
from django.utils.html import conditional_escape
from django.utils.safestring import mark_safe
from django.utils.translation import gettext

register = template.Library()

TITLE_LIMIT = 60


@register.simple_tag
def head_title(subject, *details):
    parts = [str(conditional_escape(part)) for part in (subject, *details) if part]
    title = ' - '.join(parts)
    branded = '%s · %s' % (title, conditional_escape(gettext('The Dofus Fashionista')))
    if len(unescape(branded)) <= TITLE_LIMIT:
        return mark_safe(branded)
    while len(parts) > 1 and len(unescape(title)) > TITLE_LIMIT:
        parts.pop()
        title = ' - '.join(parts)
    return mark_safe(title)
