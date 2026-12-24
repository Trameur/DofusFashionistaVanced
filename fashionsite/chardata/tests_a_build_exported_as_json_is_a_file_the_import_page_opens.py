# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Exporting a build downloads a file, and the import page has a button that opens it."""
import re

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import Char

LABELS = {'': 'Open a build exported as JSON', '/fr': 'Ouvrir un build exporté en JSON',
          '/es': 'Abrir un build exportado en JSON', '/pt': 'Abrir um build exportado em JSON',
          '/de': 'Als JSON exportierten Build öffnen'}


class ABuildExportedAsJsonIsAFileTheImportPageOpensTests(TestCase):

    def test_the_export_is_a_download_the_import_reads(self):
        player = User.objects.create_user('player', 'player@test.local', 'pw-42-solid')
        self.client.force_login(player)
        self.client.post('/import/text/', {'text': 'Gelano\nTynril Hat', 'confirm': '1',
                                           'char_class': 'Cra', 'level': '200'})
        char = Char.objects.get()
        page = self.client.get('/solution/%d/' % char.id).content.decode('utf-8')
        path = re.search(r'href="?([^" >]+)"? id="?fashionista_export_btn', page).group(1)
        export = self.client.get(path)
        self.assertEqual('attachment; filename="build-%d.json"' % char.id,
                         export['Content-Disposition'])
        read = self.client.post('/import/text/', {'text': export.content.decode('utf-8')})
        self.assertContains(read, 'Tynril Hat')

    def test_the_import_page_names_the_file_in_each_language(self):
        for prefix, label in LABELS.items():
            with self.subTest(prefix=prefix):
                page = self.client.get(prefix + '/import/text/').content.decode('utf-8')
                self.assertIn(label, page)

    def test_the_file_opened_is_read_at_once(self):
        page = self.client.get('/import/text/').content.decode('utf-8')
        opened = page[page.index('new FileReader()'):page.index('readAsText(')]
        self.assertIn('area.form.requestSubmit()', opened)
