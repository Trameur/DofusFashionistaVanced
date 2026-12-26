# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Asks the character preview for a piece one version draws with art of its own."""

import json
import os
import re
import tempfile
from io import StringIO
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from PIL import Image

from chardata import character_assets

MANIFEST = {'Chapeau_1': {'x': 0, 'y': 0, 'w': 1, 'h': 1, 'ppu': 4, 'sx': 0, 'sy': 0}}


class AVersionServesArtOfItsOwn(SimpleTestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = os.path.join(temporary.name, 'parts', 'touch-3012')
        os.makedirs(folder)
        self.manifest = 'parts-v%d.json' % character_assets.SKIN_FORMAT
        with open(os.path.join(folder, self.manifest), 'w', encoding='utf-8') as handle:
            json.dump(MANIFEST, handle)
        self.atlas = os.path.join(folder, character_assets.ATLAS_NAME)
        Image.new('RGB', (1, 1)).save(self.atlas)
        change = override_settings(CHARACTER_CACHE_DIR=temporary.name, CHARACTER_BUNDLE_DIR=None)
        change.enable()
        self.addCleanup(change.disable)

    def test_the_drawing_and_its_places_are_served(self):
        places = self.client.get('/character/parts/touch-3012/' + self.manifest)
        self.assertEqual((places.status_code, json.loads(places.content)), (200, MANIFEST))
        drawing = self.client.get('/character/parts/touch-3012/' + character_assets.ATLAS_NAME)
        with open(self.atlas, 'rb') as handle:
            self.assertEqual((drawing.status_code, b''.join(drawing.streaming_content)), (200, handle.read()))
        drawing.close()

    def test_a_number_alone_does_not_borrow_it(self):
        for skin in ('3012', 'dofus2-3012', 'touch-3013'):
            with self.subTest(skin=skin):
                self.assertEqual(self.client.get('/character/parts/%s/%s' % (skin, self.manifest)).status_code, 404)

    def test_the_web_server_reads_it_from_the_disk_too(self):
        with open(os.path.join(os.path.dirname(settings.BASE_DIR), 'docker', 'nginx.conf'), encoding='utf-8') as handle:
            pattern = re.search(r'location ~ (\^/character/parts/\S+) \{', handle.read()).group(1)
        for skin in ('3012', 'touch-3012'):
            with self.subTest(skin=skin):
                found = re.match(pattern.replace('(?<', '(?P<'), '/character/parts/%s/atlas.webp' % skin)
                self.assertEqual((found and found.group('skin'), found and found.group('piece')), (skin, 'atlas.webp'))

    def test_the_bake_takes_numbers_and_names_together(self):
        asked = []
        with mock.patch.multiple(character_assets, bundle_dir=lambda: 'bundles', ensure_pose=lambda bone: {},
                                 ensure_mount=lambda bone: {}, ensure_skin=asked.append), \
                mock.patch('chardata.management.commands.prebake_characters.Command._gear_skins',
                           return_value={96, 'touch-3012'}):
            call_command('prebake_characters', gear=True, stdout=StringIO(), stderr=StringIO())
        self.assertLessEqual({96, 'touch-3012'}, set(asked))
