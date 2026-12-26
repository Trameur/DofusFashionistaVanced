import json
from types import SimpleNamespace
from unittest.mock import patch

from django.template import Context, Template
from django.test import TestCase, override_settings

from chardata import character_look, compare_sets_view
from chardata.tests_a_character_that_cannot_be_drawn_leaves_the_class_picture import PAGE


@override_settings(CHARACTER_PREVIEW=True)
class SavedPictureTests(TestCase):

    def setUp(self):
        self.char = SimpleNamespace(id=1, char_class='Iop', gender=0, colors='', hidden_parts='')
        self.old = SimpleNamespace(item_list=[SimpleNamespace(slot='hat', id=3, item_added=True)])
        self.live = SimpleNamespace(item_list=[SimpleNamespace(slot='hat', id=4, item_added=True)])

    def test_only_the_live_hat_can_be_hidden(self):
        table = {'8-0': {'body': 21, 'head': 22, 'scale': 53}}
        with open(PAGE, encoding='utf-8') as page:
            banner = page.read().split('<div class="char-banner fm-card">', 1)[1]
        template = Template('{% load i18n localized_class %}' +
                            banner.split('<div class="char-banner-info">', 1)[0])
        with patch.multiple(character_look, _looks={None: table}, _covers={'skins': {}},
                            has_skin=lambda skin, stamps: False), patch.object(character_look, 'get_structure') as items:
            items.return_value.get_item_by_id.side_effect = lambda key: SimpleNamespace(skin=key + 30)
            for saved, solution, hat in ((True, self.old, 33), (False, self.live, 34)):
                look = character_look.get_character_look(self.char, solution)
                self.assertEqual(look['gear']['Chapeau'], hat)
                html = template.render(Context({'char': self.char, 'character_look': look,
                                                'is_generation_snapshot': saved, 'is_guest': False}))
                for control in ('gender', 'colors-toggle', 'pieces-toggle'):
                    self.assertEqual('id="character-%s"' % control in html, not saved)
                for control in ('smaller', 'larger', 'preview'):
                    self.assertIn('id="character-%s"' % control, html)

    def test_one_missing_look_keeps_both_positions_in_the_comparison(self):
        builds = [SimpleNamespace(pk=i, name=str(i), char=self.char, solution=solution)
                  for i, solution in enumerate((self.old, self.live))]
        with patch.object(compare_sets_view, 'get_character_look', side_effect=[None, {'head': 22}]), \
                patch.object(compare_sets_view, 'get_class_avatar', return_value='class.png'):
            previews = compare_sets_view._compare_previews(builds, 'dofus3')
        self.assertEqual([row['avatar'] for row in previews], ['class.png', 'class.png'])
        self.assertFalse(previews[0]['look'])
        self.assertEqual(json.loads(previews[1]['look']), {'head': 22})
