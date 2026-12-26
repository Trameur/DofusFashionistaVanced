# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Split modern.css into the stylesheets used by each page."""
import io
import os
import re

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata')
SOURCE = 'modern.css'
SHEETS = {
    'shell': 'modern-core.css',
    'solution': 'modern-solution.css',
    'encyclopedia': 'modern-encyclopedia.css',
    'gallery': 'modern-gallery.css',
    'compare': 'modern-compare.css',
    'rest': 'modern-rest.css',
}
HEADER = '/* ---------- '
FIRST_PAGE_SECTION = 'Solution stats panel'
END_OF_SOLUTION = 'Content, account, error and tool pages'
SLIDER_SECTION = 'Weight sliders and autocomplete menus'
COMMUNITY_SECTION = 'Community pages: shared builds'
COMPARISON_SECTION = 'Comparison pages: compare sets'
FIRST_ENCYCLOPEDIA_SECTION = 'Encyclopedia: index, item and set pages'
END_OF_ENCYCLOPEDIA = 'Tools: workshop and inventory'
SHELL_SECTION = 'Comparison cart, own colours for every theme'
BEGIN = '/* shell: begin */'
MARKED = re.compile(r'/\* shell: begin \*/\n(.*?)/\* shell: end \*/\n', re.S)


def _at(lines, title):
    for number, line in enumerate(lines):
        if line.startswith(HEADER + title):
            return number
    raise ValueError('no section called %r' % title)


def _next_header(lines, number):
    for after in range(number + 1, len(lines)):
        if lines[after].startswith(HEADER):
            return after
    return len(lines)


def _strip(text):
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    return '\n'.join(line.rstrip() for line in text.split('\n') if line.strip()) + '\n'


def build_sheets(source):
    """Return {sheet name: CSS text} with comments and blank lines stripped."""
    lines = source.split('\n')
    first_page = _at(lines, FIRST_PAGE_SECTION)
    cart = _at(lines, SHELL_SECTION)
    later = '\n'.join(lines[first_page:])
    marked = MARKED.findall(later)
    if BEGIN in '\n'.join(lines[:first_page]) or later.count(BEGIN) != len(marked):
        raise ValueError('a shell marker is unpaired or sits before the first page section')
    shell = '\n'.join(lines[:first_page] + lines[cart:_next_header(lines, cart)]) + '\n' + ''.join(marked)
    solution = lines[first_page:_at(lines, END_OF_SOLUTION)]
    content = lines[_at(lines, END_OF_SOLUTION):_at(lines, SLIDER_SECTION)]
    community = lines[_at(lines, COMMUNITY_SECTION):_at(lines, COMPARISON_SECTION)]
    comparison = lines[_at(lines, COMPARISON_SECTION):_at(lines, FIRST_ENCYCLOPEDIA_SECTION)]
    encyclopedia = lines[_at(lines, FIRST_ENCYCLOPEDIA_SECTION):_at(lines, END_OF_ENCYCLOPEDIA)]
    return {
        'shell': _strip(shell),
        'solution': _strip('\n'.join(solution)),
        'encyclopedia': _strip('\n'.join(encyclopedia)),
        'gallery': _strip('\n'.join(content + community)),
        'compare': _strip('\n'.join(solution + content + comparison)),
        'rest': _strip(later),
    }


def read_source():
    with io.open(os.path.join(STATIC, SOURCE), encoding='utf-8') as handle:
        return handle.read()
