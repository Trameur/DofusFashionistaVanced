# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Render and limit the site's ad units."""
from django import template
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

register = template.Library()

# Gutter rails do not count toward the page ad cap.
PAGE_CEILING = 5

FEED_EVERY = 12
FEED_LIMIT = 3
FEED_TAIL = 2

# The legacy home_top slot loads on scroll.
EAGER_SLOTS = ('content_top',)


def _claim(context):
    request = context.get('request')
    if request is None:
        return None
    taken = getattr(request, 'fm_ads_rendered', 0)
    if taken >= PAGE_CEILING:
        return None
    request.fm_ads_rendered = taken + 1
    return taken + 1


def _render(context, slot_name, css_class, ad_format='auto', full_width=True,
            counted=True):
    if not context.get('ads_enabled'):
        return ''
    slot = (context.get('ad_slots') or {}).get(slot_name)
    if not slot:
        return ''
    if counted and _claim(context) is None:
        return ''
    return render_to_string('chardata/ad_slot.html', {
        'ads_enabled': True,
        'ad_slot': slot,
        'ad_client': context.get('ad_client'),
        'extra_class': css_class,
        'ad_format': ad_format,
        'ad_full_width': 'true' if full_width else 'false',
        'ad_lazy': slot_name not in EAGER_SLOTS,
    })


@register.simple_tag(takes_context=True)
def ad_unit(context, slot_name, css_class='fm-ad-inline', ad_format='auto'):
    return _render(context, slot_name, css_class, ad_format)


@register.simple_tag(takes_context=True)
def ad_feed(context, counter, from_end, every=FEED_EVERY, limit=FEED_LIMIT,
            slot_name='list_inline'):
    """Use forloop.counter and forloop.revcounter0 for the row position."""
    try:
        counter, from_end = int(counter), int(from_end)
        every, limit = int(every), int(limit)
    except (TypeError, ValueError):
        return ''
    if every < 1 or counter < 1 or counter % every or from_end < FEED_TAIL:
        return ''
    if counter // every > limit:
        return ''
    return _render(context, slot_name, 'fm-ad-feed')


@register.simple_tag(takes_context=True)
def ad_rails(context, slot_name='rail'):
    """Both gutters use the same ad unit ID."""
    left = _render(context, slot_name, 'fm-ad-rail fm-ad-rail-left',
                   'vertical', full_width=False, counted=False)
    if not left:
        return ''
    right = _render(context, slot_name, 'fm-ad-rail fm-ad-rail-right',
                    'vertical', full_width=False, counted=False)
    return mark_safe(left + right)
