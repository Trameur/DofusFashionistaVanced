# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re

from django.core.cache import cache
from django.test import TestCase

from chardata.guides_content import slug_for
from chardata.models import Char, ItemInSharedBuild
from chardata.tests_a_class_gets_its_own_gallery import _builds

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
SET_LABELS = {'en': 'Builds wearing this set', 'fr': 'Builds qui portent cette panoplie',
              'es': 'Builds que llevan este set', 'pt': 'Builds que usam este conjunto',
              'de': 'Builds mit diesem Set'}


class LandingPageLinksTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _html(self, path):
        response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def _set_with_pieces(self):
        for path in dict.fromkeys(re.findall(r'/encyclopedia/set/[^"\s>]+',
                                             self._html('/encyclopedia/sets/'))):
            page = self._html(path)
            grid = page[page.index('encyclopedia-set-grid'):]
            pieces = list(dict.fromkeys(int(i) for i in re.findall(
                r'/encyclopedia/item/[^/]+/(\d+)-', grid)))
            if len(pieces) >= 3:
                return path, page, pieces
        self.fail('no set of three pieces')

    def _wear(self, char, pieces, game_version='dofus3'):
        ItemInSharedBuild.objects.bulk_create(
            ItemInSharedBuild(ankama_id=piece, game_version=game_version, char=char)
            for piece in pieces)

    def test_a_set_links_the_builds_wearing_it_most_pieces_first(self):
        path, page, pieces = self._set_with_pieces()
        self.assertNotIn(SET_LABELS['en'], page)
        _builds(6)
        two, three, one, private, deleted, other = Char.objects.order_by('id')
        Char.objects.filter(pk=two.pk).update(view_count=900)
        Char.objects.filter(pk=private.pk).update(link_shared=False)
        Char.objects.filter(pk=deleted.pk).update(deleted=True)
        self._wear(two, pieces[:2])
        for char in (three, private, deleted):
            self._wear(char, pieces[:3])
        self._wear(one, pieces[:1])
        self._wear(other, pieces[:3], 'retro')
        cache.clear()
        page = self._html(path)
        block = page[page.index(SET_LABELS['en']):]
        block = block[:block.index('</ul>')]
        self.assertEqual([three.char_name, two.char_name],
                         re.findall(r'<a [^>]*>([^<]*)</a>', block))

    def test_the_set_block_is_named_in_every_language(self):
        from chardata.encyclopedia_view import LOCALIZED_UI
        self.assertEqual(SET_LABELS, {language: LOCALIZED_UI[language]['builds_using_set_label']
                                      for language in LANGUAGES})

    def test_a_class_gallery_links_its_guides_and_the_setup_page(self):
        _builds(2)
        _builds(2, game_version='retro')
        for language in LANGUAGES:
            prefix = '' if language == 'en' else '/' + language
            for version in ('', '/retro'):
                path = '%s%s/sharedbuilds/cra/' % (prefix, version)
                with self.subTest(path=path):
                    page = self._html(path)
                    block = page[page.index('fm-gallery-next'):]
                    block = block[:block.index('</nav>')]
                    links = re.findall(r'href="?([^"\s>]+)', block)
                    self.assertEqual(
                        ['%s/guides/%s/' % (version, slug_for('which-element-for-my-class', language)),
                         '%s/guides/%s/' % (version, slug_for('what-to-wear-at-each-level', language)),
                         '%s%s/setup/' % (prefix, version)],
                        [re.sub('^%s(?=.*/guides/)' % prefix, '', link) for link in links])

    def test_the_whole_gallery_keeps_its_own_links(self):
        self.assertNotIn('fm-gallery-next', self._html('/sharedbuilds/'))

    def test_a_monster_with_a_weakness_links_the_weaknesses_guide(self):
        link = '/guides/%s/' % slug_for('monster-weaknesses', 'en')
        paths = list(dict.fromkeys(re.findall(r'/encyclopedia/monster/[^"\s>]+',
                                              self._html('/encyclopedia/monsters/'))))[:6]
        linked = 0
        for path in paths:
            page = self._html(path)
            weak = '<b>Weakness:</b>' in page
            linked += weak
            self.assertEqual(weak, 'href="%s"' % link in page or 'href=%s' % link in page, path)
        self.assertTrue(linked)
