# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""jQuery comes from the site itself, as its publisher released it, licence line included."""
import base64
import hashlib
import os
import re

from django.test import TestCase

COPY = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata', 'jquery-3.7.1.min.js')
RELEASED = '1H217gwSVyLSIfaLxHbE7dRb3v4mYCKbpQvzx0cegeju1MVsGrX5xXxAvs/HgeFs'


class JqueryIsOursToServeTests(TestCase):

    def test_a_page_names_the_copy_of_the_site_and_no_other(self):
        page = self.client.get('/faq/').content.decode()
        self.assertEqual(['/static/chardata/jquery-3.7.1.min.js'],
                         re.findall(r'<script[^>]*src="([^"]*/jquery[-.\d/a-z]*\.js)"', page))

    def test_the_copy_is_the_released_file(self):
        with open(COPY, 'rb') as handle:
            content = handle.read().replace(b'\r\n', b'\n')
        self.assertEqual(RELEASED, base64.b64encode(hashlib.sha384(content).digest()).decode())
        self.assertTrue(content.startswith(b'/*! jQuery v3.7.1 | (c) OpenJS Foundation'))
