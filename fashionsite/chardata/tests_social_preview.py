# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""og:image must resolve to a file that meets Facebook and Twitter's minimum preview size."""
import re
import struct

from django.contrib.staticfiles import finders
from django.test import TestCase

# the higher of the two documented floors; below it the preview renders on neither platform
PLANCHER = 200


def dimensions(chemin):
    """Width and height of a PNG or a JPEG, no dependency."""
    with open(chemin, 'rb') as fichier:
        donnees = fichier.read()
    if donnees[12:16] == b'IHDR':
        return struct.unpack('>II', donnees[16:24])
    if donnees[:2] == bytes([0xFF, 0xD8]):
        i = 2
        while i < len(donnees) - 9:
            if donnees[i] != 0xFF:
                i += 1
                continue
            marqueur = donnees[i + 1]
            if marqueur in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                            0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                hauteur, largeur = struct.unpack('>HH', donnees[i + 5:i + 9])
                return largeur, hauteur
            if marqueur in (0xD8, 0xD9) or 0xD0 <= marqueur <= 0xD7:
                i += 2
                continue
            i += 2 + struct.unpack('>H', donnees[i + 2:i + 4])[0]
    return None


class ThePreviewPictureIsBigEnoughToRenderTests(TestCase):
    """A class with no artwork gets a 16x16 placeholder from get_class_avatar, too small for a preview."""

    def setUp(self):
        import shutil
        import tempfile
        from django.contrib.auth.models import User
        from django.test import override_settings
        cards = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, cards, True)
        override = override_settings(BUILD_CARD_DIR=cards)
        override.enable()
        self.addCleanup(override.disable)
        self.owner = User.objects.create_user('previewowner',
                                              'preview@test.local',
                                              'pw-42-solid')
        self.client.force_login(self.owner)

    def _char(self, char_class='Iop', shared=True):
        import pickle as _pickle
        from chardata.models import Char
        from fashionistapulp.modelresult import ModelResultMinimal
        from fashionistapulp.structure import get_structure
        hat = next(item for item
                   in get_structure('dofus3')
                   .get_unique_items_by_type_and_level('Hat', 200)
                   if not item.removed)
        return Char.objects.create(
            name='Preview', char_name='Preview', char_class=char_class,
            char_build='Str', level=200, minimum_stats=b'',
            minimum_crits=b'', stats_weight=_pickle.dumps({'vit': 1}),
            options=b'', inclusions=b'', exclusions=b'',
            minimal_solution=_pickle.dumps(ModelResultMinimal(
                {'hat': hat.id}, {'options': {'ap_exo': False,
                                              'mp_exo': False},
                                  'origin': 'generated', 'char_level': 200,
                                  'base_stats_by_attr': {
                                      'Vitality': 0, 'Wisdom': 0,
                                      'Strength': 0, 'Intelligence': 0,
                                      'Chance': 0, 'Agility': 0},
                                  'locked_equips': {}}, {})),
            owner=self.owner, link_shared=shared, game_version='dofus3')

    def _og_image(self, char):
        from chardata.solution_view import shared_build_path
        url = (shared_build_path(char) if char.link_shared
               else '/solution/%d/' % char.id)
        response = self.client.get(url, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(response.status_code, 200, url)
        html = response.content.decode('utf-8', 'replace')
        tags = [tag for tag in re.findall('<meta[^>]*>', html)
                if 'og:image"' in tag]
        self.assertEqual(len(tags), 1,
                         '%s declares %d og:image tags' % (url, len(tags)))
        return re.search('content="([^"]*)"', tags[0]).group(1)

    def _fichier(self, url):
        """The file on disk an og:image url names, or None."""
        chemin = url.split('/static/')[-1].split('?')[0]
        return finders.find(chemin)

    def _taille(self, url):
        """Width and height of the picture an og:image url serves."""
        if '/card-large-' in url:
            import io
            from PIL import Image
            response = self.client.get('/' + url.split('://', 1)[1].split('/', 1)[1])
            self.assertEqual(response.status_code, 200, url)
            return Image.open(io.BytesIO(response.content)).size
        chemin = self._fichier(url)
        self.assertIsNotNone(chemin, 'the page names %s which is not on disk' % url)
        return dimensions(chemin)

    def test_the_class_without_artwork_gets_a_card_not_a_16_pixel_mark(self):
        from types import SimpleNamespace
        from chardata.solution_view import get_og_image
        url = get_og_image(SimpleNamespace(char_class='ClassWithNoArt', id=7))
        self.assertIn('og-card', url, 'a class without artwork offers %s' % url)

    def test_a_class_with_artwork_keeps_its_own_avatar(self):
        # the fix must not replace every other class's avatar with a generic card; they are 260x260 and clear both floors
        url = self._og_image(self._char(char_class='Cra', shared=False))
        self.assertIn('myWizardCra', url, 'Cra lost its avatar: %s' % url)

    def test_a_shared_build_offers_its_large_card(self):
        url = self._og_image(self._char(char_class='Cra'))
        self.assertIn('/card-large-', url)
        self.assertEqual((1200, 630), self._taille(url))

    def test_every_class_offers_a_picture_that_can_actually_render(self):
        """Checked over every class the site knows, not a hand-picked pair."""
        from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
        trop_petites = []
        mesurees = 0
        for char_class in sorted(LOCALIZED_CHARACTER_CLASSES):
            with self.subTest(char_class=char_class):
                url = self._og_image(self._char(char_class=char_class))
                taille = self._taille(url)
                self.assertIsNotNone(
                    taille, '%s is neither PNG nor JPEG' % url)
                mesurees += 1
                if min(taille) < PLANCHER:
                    trop_petites.append((char_class, url, taille))
        self.assertFalse(
            trop_petites, 'these previews are under %dx%d and render as no '
            'image at all: %s' % (PLANCHER, PLANCHER, trop_petites))
        # without this count, an empty class list would pass while measuring nothing
        self.assertGreaterEqual(mesurees, 19,
                                'only %d classes measured' % mesurees)

    def test_a_page_that_is_not_shared_still_offers_a_picture(self):
        url = self._og_image(self._char(shared=False))
        chemin = self._fichier(url)
        self.assertIsNotNone(chemin, 'the private page names %s' % url)
        self.assertGreaterEqual(min(dimensions(chemin)), PLANCHER)
