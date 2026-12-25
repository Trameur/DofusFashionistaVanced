# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The HTML minifier: the output of django-htmlmin (html5lib, then BeautifulSoup) in a fraction of its time.

django-htmlmin spent about two thirds of a build page's server time parsing with
html5lib. This parser is the standard library's, and the serializer repeats
what BeautifulSoup printed: attributes sorted, double quotes, empty values
written out, void tags closed with "/>", the implied html, head, body and
tbody added, comments dropped and the whitespace rules of htmlmin.minify.
"""
import re
from html.parser import HTMLParser

from django.conf import settings

# htmlmin.minify: pre, script and textarea keep their content as written
EXCLUDE_TAGS = frozenset(('pre', 'script', 'textarea'))
TEXT_FLOW = frozenset((
    'a', 'em', 'strong', 'small', 's', 'cite', 'q', 'dfn', 'abbr', 'data',
    'time', 'code', 'var', 'samp', 'kbd', 'sup', 'sub', 'i', 'b', 'u', 'mark',
    'ruby', 'rt', 'rp', 'bdi', 'bdo', 'span', 'br', 'wbr', 'ins', 'del'))
_SPACE = '((?=\\s)[^\xa0\u202f])'
_MULTI_SPACE = re.compile(_SPACE + '+', re.MULTILINE)
_SINGLE_NL = re.compile(r'^\n$', re.MULTILINE)
_ONLY_SPACE = re.compile(r'^' + _SPACE + r'+$', re.MULTILINE)
_START_SPACE = re.compile(r'^' + _SPACE + '+', re.MULTILINE)
_END_SPACE = re.compile(_SPACE + r'+$', re.MULTILINE)
_COND_COMMENT = re.compile(r'\[if .*\]>.*<!\[endif\]', re.MULTILINE | re.DOTALL)
_COND_START_SPACE = re.compile(r'(\[if .*\]>)\s+', re.MULTILINE | re.DOTALL)
_COND_END_SPACE = re.compile(r'\s+(<!\[endif\])', re.MULTILINE | re.DOTALL)
_ESCAPE = re.compile('[<>&]')
_ESCAPES = {'<': '&lt;', '>': '&gt;', '&': '&amp;'}
_NON_SPACE = re.compile(r'\S+')

# BeautifulSoup's lists
VOID = frozenset((
    'area', 'base', 'basefont', 'bgsound', 'br', 'col', 'command', 'embed', 'frame', 'hr',
    'image', 'img', 'input', 'isindex', 'keygen', 'link', 'menuitem', 'meta', 'nextid',
    'param', 'source', 'spacer', 'track', 'wbr'))
_LIST_ATTRIBUTES = {
    '*': frozenset(('accesskey', 'class', 'dropzone')), 'a': frozenset(('rel', 'rev')),
    'link': frozenset(('rel', 'rev')), 'td': frozenset(('headers',)),
    'th': frozenset(('headers',)), 'form': frozenset(('accept-charset',)),
    'object': frozenset(('archive',)), 'area': frozenset(('rel',)),
    'icon': frozenset(('sizes',)), 'iframe': frozenset(('sandbox',)),
    'output': frozenset(('for',))}
_UNESCAPED_PARENTS = frozenset(('script', 'style'))

# html5lib's tree construction, the parts our templates reach
_HEAD_TAGS = frozenset(('base', 'basefont', 'bgsound', 'link', 'meta', 'noframes',
                        'script', 'style', 'template', 'title', 'noscript'))
_CLOSES_P = frozenset((
    'address', 'article', 'aside', 'blockquote', 'center', 'details', 'dialog', 'dir',
    'div', 'dl', 'fieldset', 'figcaption', 'figure', 'footer', 'header', 'hgroup', 'main',
    'menu', 'nav', 'ol', 'p', 'search', 'section', 'summary', 'ul', 'h1', 'h2', 'h3', 'h4',
    'h5', 'h6', 'pre', 'listing', 'form', 'plaintext', 'table', 'hr', 'xmp'))
_HEADINGS = frozenset(('h1', 'h2', 'h3', 'h4', 'h5', 'h6'))
_SCOPE_FENCES = frozenset(('applet', 'caption', 'html', 'table', 'td', 'th', 'marquee',
                           'object', 'template', 'svg', 'math', 'foreignObject'))
_DROPS_FIRST_NEWLINE = frozenset(('pre', 'listing', 'textarea'))
_SVG_TAGS = {
    'altglyph': 'altGlyph', 'altglyphdef': 'altGlyphDef', 'altglyphitem': 'altGlyphItem',
    'animatecolor': 'animateColor', 'animatemotion': 'animateMotion',
    'animatetransform': 'animateTransform', 'clippath': 'clipPath', 'feblend': 'feBlend',
    'fecolormatrix': 'feColorMatrix', 'fecomponenttransfer': 'feComponentTransfer',
    'fecomposite': 'feComposite', 'feconvolvematrix': 'feConvolveMatrix',
    'fediffuselighting': 'feDiffuseLighting', 'fedisplacementmap': 'feDisplacementMap',
    'fedistantlight': 'feDistantLight', 'feflood': 'feFlood', 'fefunca': 'feFuncA',
    'fefuncb': 'feFuncB', 'fefuncg': 'feFuncG', 'fefuncr': 'feFuncR',
    'fegaussianblur': 'feGaussianBlur', 'feimage': 'feImage', 'femerge': 'feMerge',
    'femergenode': 'feMergeNode', 'femorphology': 'feMorphology', 'feoffset': 'feOffset',
    'fepointlight': 'fePointLight', 'fespecularlighting': 'feSpecularLighting',
    'fespotlight': 'feSpotLight', 'fetile': 'feTile', 'feturbulence': 'feTurbulence',
    'foreignobject': 'foreignObject', 'glyphref': 'glyphRef',
    'lineargradient': 'linearGradient', 'radialgradient': 'radialGradient',
    'textpath': 'textPath'}
_SVG_ATTRIBUTES = {
    'attributename': 'attributeName', 'attributetype': 'attributeType',
    'basefrequency': 'baseFrequency', 'baseprofile': 'baseProfile', 'calcmode': 'calcMode',
    'clippathunits': 'clipPathUnits', 'contentscripttype': 'contentScriptType',
    'contentstyletype': 'contentStyleType', 'diffuseconstant': 'diffuseConstant',
    'edgemode': 'edgeMode', 'externalresourcesrequired': 'externalResourcesRequired',
    'filterres': 'filterRes', 'filterunits': 'filterUnits', 'glyphref': 'glyphRef',
    'gradienttransform': 'gradientTransform', 'gradientunits': 'gradientUnits',
    'kernelmatrix': 'kernelMatrix', 'kernelunitlength': 'kernelUnitLength',
    'keypoints': 'keyPoints', 'keysplines': 'keySplines', 'keytimes': 'keyTimes',
    'lengthadjust': 'lengthAdjust', 'limitingconeangle': 'limitingConeAngle',
    'markerheight': 'markerHeight', 'markerunits': 'markerUnits',
    'markerwidth': 'markerWidth', 'maskcontentunits': 'maskContentUnits',
    'maskunits': 'maskUnits', 'numoctaves': 'numOctaves', 'pathlength': 'pathLength',
    'patterncontentunits': 'patternContentUnits', 'patterntransform': 'patternTransform',
    'patternunits': 'patternUnits', 'pointsatx': 'pointsAtX', 'pointsaty': 'pointsAtY',
    'pointsatz': 'pointsAtZ', 'preservealpha': 'preserveAlpha',
    'preserveaspectratio': 'preserveAspectRatio', 'primitiveunits': 'primitiveUnits',
    'refx': 'refX', 'refy': 'refY', 'repeatcount': 'repeatCount', 'repeatdur': 'repeatDur',
    'requiredextensions': 'requiredExtensions', 'requiredfeatures': 'requiredFeatures',
    'specularconstant': 'specularConstant', 'specularexponent': 'specularExponent',
    'spreadmethod': 'spreadMethod', 'startoffset': 'startOffset',
    'stddeviation': 'stdDeviation', 'stitchtiles': 'stitchTiles',
    'surfacescale': 'surfaceScale', 'systemlanguage': 'systemLanguage',
    'tablevalues': 'tableValues', 'targetx': 'targetX', 'targety': 'targetY',
    'textlength': 'textLength', 'viewbox': 'viewBox', 'viewtarget': 'viewTarget',
    'xchannelselector': 'xChannelSelector', 'ychannelselector': 'yChannelSelector',
    'zoomandpan': 'zoomAndPan'}


class _Element:
    __slots__ = ('name', 'attrs', 'children', 'foreign')

    def __init__(self, name, attrs=(), foreign=False):
        self.name = name
        self.attrs = attrs
        self.children = []
        self.foreign = foreign


class _Comment(str):
    __slots__ = ()


def _escape(text):
    return _ESCAPE.sub(lambda m: _ESCAPES[m.group()], text)


def _attribute(name, value):
    value = _escape(value)
    quote = '"'
    if '"' in value:
        if "'" in value:
            value = value.replace('"', '&quot;')
        else:
            quote = "'"
    return '%s=%s%s%s' % (name, quote, value, quote)


class _TreeBuilder(HTMLParser):

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.doctype = None
        self.html = _Element('html')
        self.head = None
        self.body = None
        self.stack = [self.html]
        self.mode = 'before_head'
        self.drop_newline = False

    # Tree helpers

    @property
    def current(self):
        return self.stack[-1]

    def _append_text(self, parent, text):
        children = parent.children
        if children and type(children[-1]) is str:
            children[-1] += text
        else:
            children.append(text)

    def _open_head(self):
        self.head = _Element('head')
        self.html.children.append(self.head)
        self.stack.append(self.head)
        self.mode = 'in_head'

    def _close_head(self):
        while self.current is not self.html:
            self.stack.pop()
        self.mode = 'after_head'

    def _open_body(self, attrs=()):
        self.body = _Element('body', attrs)
        self.html.children.append(self.body)
        self.stack.append(self.body)
        self.mode = 'in_body'

    def _ensure_body(self):
        if self.mode == 'before_head':
            self._open_head()
        if self.mode == 'in_head':
            self._close_head()
        if self.mode == 'after_head':
            self._open_body()

    def _in_scope(self, name, fences=_SCOPE_FENCES):
        for element in reversed(self.stack):
            if element.name == name:
                return True
            if element.name in fences:
                return False
        return False

    def _pop_until(self, name):
        while len(self.stack) > 1:
            element = self.stack.pop()
            if element.name == name:
                return

    def _close_implied(self, name):
        current = self.current.name
        if (name in _CLOSES_P or name in ('li', 'dd', 'dt')) and self._in_scope(
                'p', _SCOPE_FENCES | {'button'}):
            self._pop_until('p')
        if name in _HEADINGS and self.current.name in _HEADINGS:
            self.stack.pop()
        elif name == 'li' and self._in_scope('li', _SCOPE_FENCES | {'ol', 'ul'}):
            self._pop_until('li')
        elif name in ('dd', 'dt'):
            for element in reversed(self.stack):
                if element.name in ('dd', 'dt'):
                    self._pop_until(element.name)
                    break
                if element.name not in ('address', 'div', 'p') and element.name in _CLOSES_P:
                    break
        elif name in ('option', 'optgroup') and current == 'option':
            self.stack.pop()
        elif name in ('td', 'th', 'tr', 'tbody', 'thead', 'tfoot'):
            if name in ('td', 'th') and current in ('td', 'th'):
                self.stack.pop()
            elif name == 'tr' and self._in_scope('tr', {'table', 'html'}):
                self._pop_until('tr')
            elif name in ('tbody', 'thead', 'tfoot'):
                for section in ('tbody', 'thead', 'tfoot'):
                    if self._in_scope(section, {'table', 'html'}):
                        self._pop_until(section)
            if name == 'tr' and self.current.name == 'table':
                self._push(_Element('tbody'))
            elif name in ('td', 'th') and self.current.name in ('table', 'tbody', 'thead', 'tfoot'):
                if self.current.name == 'table':
                    self._push(_Element('tbody'))
                self._push(_Element('tr'))

    def _push(self, element):
        self.current.children.append(element)
        self.stack.append(element)

    def _foreign(self):
        return self.current.foreign and self.current.name != 'foreignObject'

    # Parser events

    def handle_decl(self, decl):
        if decl[:7].lower() == 'doctype':
            self.doctype = decl[7:].strip()
            if self.doctype.lower() == 'html':
                self.doctype = 'html'

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, False)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, True)

    def _start(self, tag, attrs, self_closing):
        self.drop_newline = False
        if tag == 'html':
            if not self.html.attrs:
                self.html.attrs = self._attrs(tag, attrs, False)
            return
        if self.mode == 'before_head':
            if tag == 'head':
                self._open_head()
                return
            self._open_head()
        if self.mode == 'in_head' and tag not in _HEAD_TAGS:
            self._close_head()
        if self.mode == 'after_head':
            if tag in _HEAD_TAGS:
                self.stack.append(self.head)
                self._add(tag, attrs, self_closing)
                if self.current is self.head:
                    self.stack.pop()
                return
            if tag == 'body':
                self._open_body(self._attrs(tag, attrs, False))
                return
            self._open_body()
        if tag in ('body', 'head'):
            return
        self._add(tag, attrs, self_closing)

    def _add(self, tag, attrs, self_closing):
        foreign = tag in ('svg', 'math') or self._foreign()
        if foreign:
            tag = _SVG_TAGS.get(tag, tag)
        else:
            self._close_implied(tag)
        element = _Element(tag, self._attrs(tag, attrs, foreign), foreign)
        self.current.children.append(element)
        if tag in VOID and not foreign:
            return
        if foreign and self_closing:
            return
        self.stack.append(element)
        if tag in _DROPS_FIRST_NEWLINE:
            self.drop_newline = True

    @staticmethod
    def _attrs(tag, attrs, foreign):
        seen = {}
        lists = _LIST_ATTRIBUTES.get(tag)
        for name, value in attrs:
            if foreign:
                name = _SVG_ATTRIBUTES.get(name, name)
            if name in seen:
                continue
            if value is None:
                value = ''
            elif name in _LIST_ATTRIBUTES['*'] or (lists and name in lists):
                value = ' '.join(_NON_SPACE.findall(value))
            seen[name] = value
        return ' '.join(_attribute(name, value) for name, value in sorted(seen.items()))

    def handle_endtag(self, tag):
        self.drop_newline = False
        if tag in ('html', 'body'):
            return
        if tag == 'head':
            if self.mode == 'before_head':
                self._open_head()
            if self.mode == 'in_head':
                self._close_head()
            return
        if self._foreign():
            tag = _SVG_TAGS.get(tag, tag)
        for element in reversed(self.stack):
            # Any heading end tag closes the open heading, as </h1> closes an h3
            if element.name == tag or (tag in _HEADINGS and element.name in _HEADINGS):
                self._pop_until(element.name)
                if self.mode == 'in_head' and self.current is self.html:
                    self.stack.append(self.head)
                return
            if element is self.body or element is self.head:
                break
        if tag == 'p':
            self._ensure_body()
            self.current.children.append(_Element('p'))
        elif tag == 'br':
            self._ensure_body()
            self.current.children.append(_Element('br'))

    def handle_data(self, data):
        if self.drop_newline:
            self.drop_newline = False
            if data.startswith('\n'):
                data = data[1:]
            if not data:
                return
        if self.mode != 'in_body' and (self.current is self.html or self.current is self.head):
            stripped = data.lstrip(' \t\n\r\f')
            if not stripped:
                if self.mode == 'in_head' or self.mode == 'after_head':
                    self._append_text(self.current, data)
                return
            if self.mode == 'in_head' or self.mode == 'after_head':
                if len(stripped) < len(data):
                    self._append_text(self.current, data[:len(data) - len(stripped)])
            self._ensure_body()
            data = stripped
        self._append_text(self.current, data)

    def handle_comment(self, data):
        if self.mode == 'before_head':
            return
        self.current.children.append(_Comment(data))

    def finish(self):
        self.close()
        self._ensure_body()
        return self.html


def _serialize(element, out):
    name = element.name
    out.append('<%s %s>' % (name, element.attrs) if element.attrs else '<%s>' % name)
    if name in VOID and not element.foreign:
        out[-1] = out[-1][:-1] + '/>'
        return
    children = element.children
    if name in EXCLUDE_TAGS:
        _serialize_raw(element, out)
    else:
        last = len(children) - 1
        for i, child in enumerate(children):
            kind = type(child)
            if kind is _Element:
                _serialize(child, out)
            elif kind is _Comment:
                if _COND_COMMENT.search(child):
                    text = _MULTI_SPACE.sub(' ', child)
                    text = _COND_START_SPACE.sub(r'\1', text)
                    text = _COND_END_SPACE.sub(r'\1', text)
                    out.append('<!--%s-->' % text)
            else:
                before = i > 0 and type(children[i - 1]) is _Element and children[i - 1].name in TEXT_FLOW
                after = i < last and type(children[i + 1]) is _Element and children[i + 1].name in TEXT_FLOW
                out.append(_minify_text(child, before, after, name in _UNESCAPED_PARENTS))
    out.append('</%s>' % name)


def _minify_text(text, before, after, raw):
    text = _MULTI_SPACE.sub(' ', text)
    text = _ONLY_SPACE.sub(' ' if before and after else '', text)
    text = _START_SPACE.sub(' ' if before else '', text)
    text = _END_SPACE.sub(' ' if after else '', text)
    text = _SINGLE_NL.sub('', text)
    return text if raw else _escape(text)


def _serialize_raw(element, out):
    """An excluded element's content, as BeautifulSoup prints it without minifying."""
    for child in element.children:
        kind = type(child)
        if kind is _Element:
            out.append('<%s %s>' % (child.name, child.attrs) if child.attrs else '<%s>' % child.name)
            if child.name in VOID and not child.foreign:
                out[-1] = out[-1][:-1] + '/>'
                continue
            _serialize_raw(child, out)
            out.append('</%s>' % child.name)
        elif kind is _Comment:
            out.append('<!--%s-->' % child)
        else:
            out.append(child if element.name in _UNESCAPED_PARENTS else _escape(child))


def minify(html):
    builder = _TreeBuilder()
    builder.feed(html)
    root = builder.finish()
    out = ['<!DOCTYPE %s>' % builder.doctype] if builder.doctype is not None else []
    _serialize(root, out)
    return ''.join(out)


class MarkRequestMiddleware:
    """Last in MIDDLEWARE: a response made before the request reached it (a redirect, a refusal) stays as it is."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request._reached_minifier_mark = True
        return self.get_response(request)


class HtmlMinifyMiddleware:
    """Minifies the HTML responses as htmlmin.middleware did: not under DEBUG, not where a view sets minify_response False."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (getattr(settings, 'HTML_MINIFY', not settings.DEBUG)
                and getattr(request, '_reached_minifier_mark', False)
                and 'text/html' in response.get('Content-Type', '')
                and getattr(response, 'minify_response', True)
                and not response.streaming):
            response.content = minify(response.content.decode(response.charset or 'utf-8'))
            response['Content-Length'] = len(response.content)
        return response
