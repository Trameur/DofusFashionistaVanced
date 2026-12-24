# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A preview file cut short by an unfinished copy of the cache is a 404, like a missing one."""
import json
import os
import tempfile

from django.test import SimpleTestCase, override_settings

from chardata import character_assets


class AHalfCopiedPreviewFileAnswersNotFound(SimpleTestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        cache = override_settings(CHARACTER_CACHE_DIR=folder.name,
                                  CHARACTER_BUNDLE_DIR=None)
        cache.enable()
        self.addCleanup(cache.disable)
        self.skin = character_assets._manifest_path('80')
        self.mount = character_assets._mount_manifest('639')
        self.whole = {
            self.skin: json.dumps({'Tete_0': [{'x': 0, 'y': 0, 'w': 1, 'h': 1}]}),
            self.mount: json.dumps({'parts': {'1': {'x': 0}}, 'orientations': {}})}
        for path in self.whole:
            os.makedirs(os.path.dirname(path))
        for path, name in ((self.skin, character_assets.ATLAS_NAME), (self.mount, '1.png')):
            with open(os.path.join(os.path.dirname(path), name), 'wb') as handle:
                handle.write(b'art')
        self.urls = (
            '/character/parts/80/parts-v%d.json' % character_assets.SKIN_FORMAT,
            '/character/parts/80/atlas.webp',
            '/character/mount/639/parts-v%d.json' % character_assets.MOUNT_FORMAT,
            '/character/mount/639/1.png')

    def _statuses(self, kept):
        for path, text in self.whole.items():
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(text[:int(len(text) * kept)])
        statuses = []
        for url in self.urls:
            response = self.client.get(url)
            statuses.append(response.status_code)
            response.close()
        return statuses

    def test_a_whole_file_is_served(self):
        self.assertEqual([200] * 4, self._statuses(1))

    def test_a_file_cut_in_the_middle_answers_404(self):
        self.client.raise_request_exception = False
        self.assertEqual([404] * 4, self._statuses(0.5))

    def test_an_empty_file_answers_404(self):
        self.client.raise_request_exception = False
        self.assertEqual([404] * 4, self._statuses(0))
