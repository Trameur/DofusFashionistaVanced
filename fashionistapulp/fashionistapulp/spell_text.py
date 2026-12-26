# -*- coding: utf-8 -*-

# Copyright (C) 2020 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

"""Read special spell names and tooltips from item text."""

import re

# Unity rich text for the element icons.
_SPRITE = re.compile(r'<sprite\s+name="[^"]*"\s*/?>')
_MARKUP = re.compile(r'<[^<>]{1,40}>')

_BULLETS = ('•', '▪', '●', '·')

_HEAD_LIMIT = 80


# The archive stores spell references as {{spell,id,rank::name}}. Dofus 2 uses single braces.
_TEMPLATE = re.compile(r'\{\{?[^{}]*?::([^{}]*?)\}\}?')


def resolve_templates(text):
    return _TEMPLATE.sub(lambda match: match.group(1), text or '')


def clean_text(text):
    """Strip rich text tags and expand spell names."""
    text = _MARKUP.sub('', _SPRITE.sub('', text or ''))
    return re.sub(r'[ \t]{2,}', ' ', resolve_templates(text)).strip()


def clean_line(line):
    text = clean_text(line)
    while text[:1] in _BULLETS:
        text = text[1:].strip()
    return re.sub(r'\s{2,}', ' ', text)


def _is_head(line):
    text = clean_line(line)
    return (bool(text) and len(text) <= _HEAD_LIMIT and text.endswith(':')
            and line.strip()[:1] not in _BULLETS)


def fold_spell_blocks(lines):
    """Return (display lines, {spell name: tooltip}).
    A spell block starts with its name on a line of its own."""
    kept = []
    tooltips = {}
    heading = None
    body = []

    def close():
        if heading is None:
            return
        name = clean_line(heading).rstrip(':').strip()
        if body and name:
            kept.append(name)
            tooltips[name] = ' '.join(body)
        else:
            kept.append(resolve_templates(heading))

    for line in lines or []:
        if _is_head(line):
            close()
            heading, body = line, []
        elif heading is not None:
            text = clean_line(line)
            if text:
                body.append(text)
        else:
            kept.append(line)
    close()
    return kept, tooltips
