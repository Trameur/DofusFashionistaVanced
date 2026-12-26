# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""{% capture as name %}...{% endcapture %} renders reusable text and keeps nested blocks in the template."""

from django import template
from django.utils.safestring import mark_safe

register = template.Library()


class CaptureNode(template.Node):
    def __init__(self, nodelist, variable):
        self.nodelist = nodelist
        self.variable = variable

    def render(self, context):
        # Captured text already follows the page's autoescaping rules.
        context[self.variable] = mark_safe(self.nodelist.render(context))
        return ''


@register.tag
def capture(parser, token):
    bits = token.split_contents()
    if len(bits) != 3 or bits[1] != 'as':
        raise template.TemplateSyntaxError(
            "'%s' expects: {%% capture as name %%}" % bits[0])
    nodelist = parser.parse(('endcapture',))
    parser.delete_first_token()
    return CaptureNode(nodelist, bits[2])
