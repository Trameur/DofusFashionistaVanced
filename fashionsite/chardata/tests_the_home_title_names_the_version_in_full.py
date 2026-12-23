# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The home title of a version names it in full, not by its number alone."""
import re

from django.test import TestCase


class TheHomeTitleNamesTheVersionInFullTests(TestCase):

    def test_each_version(self):
        for path, name in (('/fr/dofus2/', 'Dofus 2'), ('/fr/beta/', 'Dofus 3 Beta'),
                           ('/fr/retro/', 'Dofus Retro'), ('/fr/touch/', 'Dofus Touch')):
            with self.subTest(path=path):
                page = self.client.get(path).content.decode('utf-8')
                title = re.search(r'<h1[^>]*home-title[^>]*>(.*?)</h1>', page, re.S).group(1)
                self.assertTrue(title.strip().endswith('· ' + name), title)
