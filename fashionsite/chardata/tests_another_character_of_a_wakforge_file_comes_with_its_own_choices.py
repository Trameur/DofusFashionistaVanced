# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
"""Picking another character of a WakForge file shows that character before it is brought in."""

import json
import re

from chardata import wakfu_build_options, wakfu_forge_code
from chardata.models import Char
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import BROWSER
from chardata.wakfu_solution_for_tests import ResultPageCase, pieces

FIELD = re.compile(r'<input[^>]*type="(?:hidden|number)"[^>]*>|<select.*?</select>'
                   r'|<input[^>]*type="checkbox"[^>]*>', re.S)


def attribute(tag, name):
    found = re.search(r'\b%s="?([^"\s>]*)' % name, tag)
    return found and found.group(1)


class AnotherCharacterOfAWakforgeFileTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        worn = pieces(80)

        def code(breed, level):
            return wakfu_forge_code.write(wakfu_forge_code.Sheet(
                breed, level, {}, {place: wakfu_forge_code.Slot(ident, ('fire', 'air'), (), None)
                                   for place, ident in worn.items()}, (), (), None, None))
        self.text = json.dumps({'characters': [
            {'id': 1, 'name': 'Zorglub', 'buildCode': code(8, 110)},
            {'id': 2, 'name': 'Quietus', 'buildCode': code(9, 80)}]})

    def post(self, **fields):
        return self.client.post('/wakfu/import/text/', {'text': self.text, **fields},
                                HTTP_USER_AGENT=BROWSER)

    def form(self, response):
        """What a browser sends of the preview's form, untouched."""
        page = response.content.decode().split('wakfu-import-outside', 1)[1].split('</form>')[0]
        sent = {}
        for tag in FIELD.findall(page):
            name = attribute(tag, 'name')
            if tag.startswith('<select'):
                chosen = [one for one in re.findall(r'<option[^>]*>', tag) if 'selected' in one]
                sent[name] = attribute((chosen or re.findall(r'<option[^>]*>', tag))[0], 'value')
            elif 'checkbox' not in tag:
                sent[name] = attribute(tag, 'value')
            elif 'checked' in tag:
                sent.setdefault(name, []).append(attribute(tag, 'value'))
        sent.pop('text')
        return sent

    def made(self):
        return Char.objects.exclude(pk=self.char.pk)

    def test_the_other_character_is_shown_before_it_is_made(self):
        first = self.form(self.post())
        self.assertEqual(('0', '8', '110'), (first['build'], first['class'], first['level']))
        response = self.post(**{**first, 'build': '1', 'confirm': '1'})
        self.assertFalse(self.made().exists())
        self.assertContains(response, 'This is another build of your file')
        second = self.form(response)
        self.assertEqual(('1', '9', '80'), (second['build'], second['class'], second['level']))
        self.assertEqual(302, self.post(**second, confirm='1').status_code)
        char = self.made().get()
        self.assertEqual((80, 9), (char.level, wakfu_build_options.read(char).class_id))
        self.assertEqual('Quietus', char.name)

    def test_checking_again_reads_the_other_character(self):
        first = self.form(self.post())
        second = self.form(self.post(**{**first, 'build': '1'}))
        self.assertEqual(('9', '80'), (second['class'], second['level']))

    def test_the_answers_given_for_the_character_shown_stay(self):
        second = self.form(self.post(**{**self.form(self.post()), 'build': '1'}))
        again = self.form(self.post(**{**second, 'level': '95', 'class': '7'}))
        self.assertEqual(('1', '7', '95'), (again['build'], again['class'], again['level']))
        self.assertEqual(302, self.post(**again, confirm='1').status_code)
        self.assertEqual(95, self.made().get().level)
