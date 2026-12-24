# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""HIDE_CAUGHT_UP_BETAS and the Wakfu flag each decide their own versions in the menus, the sitemap and the canonicals."""
import itertools
import re

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings

from chardata.data_versions import steps_aside
from fashionistapulp.game_versions import main_of, version_keys
from fashionsite import urls

BETAS = {key for key in version_keys() if steps_aside(key)}
LIVE = set(version_keys()) - BETAS
WAKFU = {'wakfu'} if settings.EXPERIMENTS.get('WAKFU') else set()
SITE = 'https://dofusfashionista.gg'


def stamped(beta_stamp):
    return dict(settings.SITE_VERSIONS, **{key: beta_stamp for key in BETAS},
                **{main_of(key): '1.10.0' for key in BETAS})


def cases():
    """(settings, whether the menus list the betas, whether search engines are sent to them)."""
    for hide, (stamp, ahead) in itertools.product((True, False), (('1.9.0', False), ('1.11.0', True))):
        yield override_settings(HIDE_CAUGHT_UP_BETAS=hide, SITE_VERSIONS=stamped(stamp)), ahead or not hide, ahead


def canonical(page):
    link = re.search(r'<link[^>]*rel="?canonical[^>]*>', page).group(0)
    return re.search(r'href="?([^">\s]+)', link).group(1)


class TheBetasAndWakfuAreListedIndependentlyTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _page(self, path):
        cache.clear()
        response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def test_the_menus_of_every_game_list_the_same_versions(self):
        paths = ['/', '/setup/', '/touch/', '/encyclopedia/']
        paths += [path.replace('/', '/wakfu/', 1) for path in ('/', '/setup/', '/encyclopedia/') if WAKFU]
        for case, listed, _indexed in cases():
            with case:
                for path in paths:
                    with self.subTest(path=path, listed=listed):
                        page = self._page(path)
                        named = re.findall(r'<a [^>]*data-version="(\w+)"', page)
                        self.assertEqual(LIVE | WAKFU | (BETAS if listed else set()), set(named))
                        self.assertEqual(len(set(named)), len(named))
                        self.assertNotIn('caught-up-note', page)

    def test_the_sitemap_and_the_canonicals_follow_the_stamps_and_the_flag(self):
        for case, _listed, indexed in cases():
            with case:
                pages = urls._sitemap_pages(SITE)
                homes = {key for key in BETAS | {'wakfu'} if '<loc>%s/%s/</loc>' % (SITE, key) in pages}
                self.assertEqual(WAKFU | (BETAS if indexed else set()), homes)
                for key in sorted(BETAS):
                    with self.subTest(version=key, indexed=indexed):
                        target = key if indexed else main_of(key)
                        self.assertEqual('%s/%s/' % (SITE, target), canonical(self._page('/%s/' % key)))
                for key in WAKFU:
                    self.assertEqual('%s/%s/' % (SITE, key), canonical(self._page('/%s/' % key)))
