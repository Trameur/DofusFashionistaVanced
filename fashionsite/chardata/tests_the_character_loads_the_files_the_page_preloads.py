import json
from unittest.mock import patch

from django.test import TestCase

from chardata import character_assets as assets
from chardata import tests_a_character_that_cannot_be_drawn_leaves_the_class_picture as preview
from chardata.tests_only_one_complete_character_draws_in_each_frame import SCENE


class PreloadedArtTests(TestCase):
    _node = preview.ACharacterThatCannotBeDrawnLeavesTheClassPicture._node

    @patch.object(assets, 'asset_token', return_value='test+1')
    def test_disk_manifests_and_textures_use_only_the_versions_in_the_look(self, token):
        look = {'body': 1, 'head': 2, 'gear': {'Hat': 3}, 'bones': 'ride',
                'mount': {'bone': 5, 'slot': 'seat'},
                'files': {'1': 'body', '2': 'head', '3': 'hat',
                          'pose-ride': 'pose', 'mount-5': 'pony'}}
        options = {'assetVersion': token(), 'assetFormats': assets.asset_formats()}
        steps = """
            var disk = global.fetch;
            global.fetch = async function(url) {
                var response = await disk(url);
                if (url.includes('/parts/1/')) {
                    var data = await response.json();
                    data.fingerprint = 'different';
                }
                return response;
            };
            await show(%s, %s);
            check(tasks.size === 1);
            console.log(JSON.stringify(requested));
        """ % (json.dumps(look), json.dumps(options))
        output = self._node(SCENE % (json.dumps(preview.SCRIPT), steps))
        urls = [link['url'] for link in assets.preload_links(look)]
        urls.append('/character/mount/5/7.png?v=test%2B1&art=pony')
        self.assertCountEqual(json.loads(output.splitlines()[0]), urls)
