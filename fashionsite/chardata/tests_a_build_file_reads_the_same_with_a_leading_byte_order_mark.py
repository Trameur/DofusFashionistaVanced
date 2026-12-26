# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import json

from django.test import SimpleTestCase

from chardata import fashionista_build, wakfu_build_file, wakfu_text_build
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import BROWSER, _ImportPage
from chardata.wakfu_solution_for_tests import ResultPageCase
from fashionistapulp.structure import get_structure

DOFUS = '\ufeff{"format":"fashionista-build","version":1,"game":"dofus3","items":[14063]}'


class ALeadingMarkIsRemovedOnceTests(SimpleTestCase):

    def test_a_dofus_paste_keeps_the_hat(self):
        self.assertTrue(fashionista_build.looks_sent(DOFUS))
        hat = get_structure('dofus3').get_item_by_ankama_id(14063)
        self.assertEqual([hat.id], fashionista_build.read_build(DOFUS)['item_ids'])
        self.assertEqual(DOFUS[1:], fashionista_build.decode_link_data(DOFUS))

    def test_a_mark_inside_a_name_is_preserved(self):
        self.assertEqual('A\ufeffB', fashionista_build.parse_json(' \ufeff {"name":"A\ufeffB"} ')['name'])
        with self.assertRaises(fashionista_build.FormatError):
            fashionista_build.parse_json('\ufeff' + DOFUS)

    def test_a_wakforge_file_is_still_distinct_from_our_file(self):
        foreign = '\ufeff{"characters":[{"name":"Cloud","buildCode":"abc"}]}'
        self.assertFalse(wakfu_text_build.is_file(foreign))
        self.assertFalse(wakfu_text_build.is_file('\ufeffIop 110\nGobball Amulet'))


class ADofusFileWithAMarkTests(_ImportPage):

    def test_the_paste_and_build_endpoints_recognise_the_same_dofus_file(self):
        hat = get_structure('dofus3').get_item_by_ankama_id(14063)
        for path, data in (('/import/text/', {'text': DOFUS}),
                           ('/import/build/', {'data': DOFUS, 'hop': '1'})):
            with self.subTest(path=path):
                response = self.client.post(path, data, HTTP_USER_AGENT=BROWSER)
                self.assertEqual(200, response.status_code)
                self.assertEqual([hat.id], [piece['id'] for piece in response.context['matched']])


class AWakfuFileWithAMarkTests(ResultPageCase):

    def test_the_wakfu_reader_recognises_the_same_choices(self):
        payload = wakfu_build_file.export_build(self.char)
        payload.pop('set', None)
        text = '\ufeff' + json.dumps(payload)
        self.assertTrue(wakfu_text_build.is_file(text))
        self.assertEqual(self.choices(), wakfu_build_file.read(text).choices)
