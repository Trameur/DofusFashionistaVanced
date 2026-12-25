# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The HTML minifier writes byte for byte what django-htmlmin wrote, narrow no-break spaces aside, so pages and the tests reading them see no change."""
import unittest

from django.http import HttpResponse, JsonResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from chardata.html_minify import HtmlMinifyMiddleware, minify

try:
    from htmlmin.minify import html_minify
except ImportError:
    html_minify = None

SNIPPETS = [
    '<!DOCTYPE html>\n<html lang="en">\n<head>\n  <meta charset="utf-8">\n  <title> A  title </title>\n'
    '  <script>\n  var a = 1 < 2 && "x";\n  </script>\n  <style> a  {  color : red } </style>\n'
    '</head>\n<body class="b  a">\n<!-- gone -->\n<p>One <b>two</b> <i>three</i>  four</p>\n</body>\n</html>\n',
    '<a z="1" b=\'2\' c>t</a> <span>u</span> <div>  v </div>',
    '<table><tr><td>1</td></tr></table><table><thead><tr><th>h</th></tr></thead><tr><td>2</td></tr></table>',
    '<p>a<div>b</div><ul><li>1<li>2</ul><dl><dt>t<dd>d</dl><select><option>a<option>b</select>',
    '<textarea>\n  a < b </textarea><pre>\n  x  <b> y </b></pre><pre><!-- kept --></pre>',
    '<p>a &amp; b &nbsp; &lt; c &#39; &eacute;</p><input value="a&quot;b" title="it\'s" disabled>',
    '<input value="both &quot; and \'">',
    '<svg viewBox="0 0 1 1" class="i"><path d="M0"/><linearGradient id=g></linearGradient>'
    '<use xlink:href="#g"/></svg>',
    'hello <b>x</b>', '', '   ', '<div "position:relative; z-index:1" class=\'b\'>x</div>',
    '<br/><hr><img src="a.png" alt=""><p></p></p><span>a</span>\n<!-- c -->\n<span>b</span>',
    '<h1>a<h2>b</h2></h1><form><button>x</button></form><noscript><img src="n.png"></noscript>',
    '<a href="?a=1&b=2">l</a><a href="?a=1&amp;b=2">m</a>',
    '<h3 class=\'text\'>Account</h1><table><tr><td>a</td></tr></table>',
    '<p>Credits<ui>\n<li>one</li>\n</ui>\n<br/> <b>Fonts:</b></p>',
]


@unittest.skipIf(html_minify is None, 'django-htmlmin is not installed')
class TheMinifierWritesWhatDjangoHtmlminWroteTests(SimpleTestCase):

    def test_each_edge_case_comes_out_the_same(self):
        for snippet in SNIPPETS:
            with self.subTest(snippet=snippet[:60]):
                self.assertEqual(html_minify(snippet), minify(snippet))


@unittest.skipIf(html_minify is None, 'django-htmlmin is not installed')
class AWholePageComesOutTheSameTests(TestCase):

    @override_settings(HTML_MINIFY=False)
    def test_the_home_and_the_support_pages_come_out_the_same(self):
        for path in ('/', '/support/', '/fr/'):
            with self.subTest(path=path):
                raw = self.client.get(path, follow=True).content.decode('utf-8')
                self.assertGreater(len(raw), 5000)
                self.assertEqual(html_minify(raw), minify(raw))


class ANumberStaysOnOneLineTests(SimpleTestCase):

    def test_the_narrow_space_between_thousands_is_kept(self):
        self.assertIn('<p>1\u202f400 x</p>', minify('<p>1\u202f400   x</p>'))


class TheMiddlewareMinifiesOnlyWhatHtmlminDidTests(SimpleTestCase):

    def _run(self, response, mark=True):
        request = RequestFactory().get('/')
        if mark:
            request._reached_minifier_mark = True
        return HtmlMinifyMiddleware(lambda r: response)(request)

    @override_settings(HTML_MINIFY=True)
    def test_an_html_page_is_minified(self):
        response = self._run(HttpResponse('<p>  a  </p>'))
        self.assertEqual(b'<html><head></head><body><p>a</p></body></html>', response.content)
        self.assertEqual(str(len(response.content)), response['Content-Length'])

    @override_settings(HTML_MINIFY=True)
    def test_a_view_can_keep_its_fragment(self):
        response = HttpResponse('<p>  a  </p>')
        response.minify_response = False
        self.assertEqual(b'<p>  a  </p>', self._run(response).content)

    @override_settings(HTML_MINIFY=True)
    def test_json_is_left_alone(self):
        self.assertEqual(b'{"a": "  b  "}', self._run(JsonResponse({'a': '  b  '})).content)

    @override_settings(HTML_MINIFY=True)
    def test_a_response_made_before_the_mark_is_left_alone(self):
        self.assertEqual(b'<p>  a  </p>', self._run(HttpResponse('<p>  a  </p>'), mark=False).content)

    @override_settings(DEBUG=True)
    def test_debug_keeps_the_page_as_written(self):
        self.assertEqual(b'<p>  a  </p>', self._run(HttpResponse('<p>  a  </p>')).content)
