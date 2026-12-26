# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import contextlib
from unittest import mock

from django.template.loader import render_to_string
from django.test import TestCase
from django.utils import translation

from chardata import wakfu_catalogue_data as catalogue
from chardata import wakfu_catalogue_view as view
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text as game_text
from chardata.wakfu_flag_for_tests import wakfu_flag


class WakfuEffectLevelsTests(TestCase):
    def separate_reads(self, one):
        with contextlib.closing(data.connect()) as conn:
            source = game_text.TextSource(conn, 'en')
            if one.max_level <= catalogue.EVERY_LEVEL_UP_TO:
                levels = range(1, one.max_level + 1)
            else:
                levels = {1, one.max_level}
                for effect in game_text.effects_of_container(conn, 'STATE', one.id):
                    levels.update(level for level in (effect.min_level, effect.max_level)
                                  if level and 1 < level < one.max_level)
            return catalogue._steps(sorted(levels),
                                    lambda level: catalogue._state_lines(source, one.id, level))

    def test_the_same_effects_are_rendered_for_each_level_after_one_read(self):
        with wakfu_flag(True), translation.override('en'):
            held = catalogue.catalogue('en')
            for family, entries in (('state', held.states), ('sublimation', held.sublimations)):
                with self.subTest(family=family):
                    one = max((item for item in entries if item.lines),
                              key=lambda item: item.max_level)
                    self.assertGreater(one.max_level, 1)
                    named = catalogue.links().by_state.get(one.id, ())
                    steps = view._steps(self.separate_reads(one), named, 'en')
                    expected = render_to_string('chardata/wakfu/encyclopedia_steps.html',
                                                {'steps': steps})
                    path = view.detail_path('encyclopedia_' + family, one.id, one.name)
                    self.assertEqual(200, self.client.get(path).status_code)
                    with mock.patch.object(game_text, 'effects_of_container',
                                           wraps=game_text.effects_of_container) as read:
                        response = self.client.get(path)
                    self.assertEqual(200, response.status_code)
                    self.assertEqual(steps, response.context['steps'])
                    self.assertContains(response, expected, html=True)
                    self.assertEqual(1, sum(call.args[1:] == ('STATE', one.id)
                                            for call in read.call_args_list))
