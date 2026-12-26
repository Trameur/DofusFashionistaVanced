from urllib.parse import urlsplit

from django.core.cache import cache
from django.test import TestCase

from chardata.models import Char
from chardata.solution_view import shared_build_path
from chardata.tests_the_touch_gallery_filters_on_temporix import _solution


class GalleryBuildLinkTests(TestCase):

    def test_dot_segments_are_replaced_in_the_published_gallery_link(self):
        cache.clear()
        self.addCleanup(cache.clear)
        chars = [
            Char.objects.create(
                name='Paper Set', char_name=name, char_class='Cra', char_build='Str',
                level=64, minimal_solution=_solution(False), link_shared=True)
            for name in ('.', '..')
        ]
        response = self.client.get('/sharedbuilds/', HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, response.status_code)
        links = {card['char'].pk: card['link'] for card in response.context['builds']}
        for char in chars:
            with self.subTest(name=char.char_name):
                path = urlsplit(links[char.pk]).path
                self.assertEqual(shared_build_path(char), path)
                self.assertNotIn(char.char_name, path.split('/'))
                self.assertContains(response, links[char.pk])
                self.assertEqual(200, self.client.get(path, HTTP_ACCEPT_LANGUAGE='en').status_code)
