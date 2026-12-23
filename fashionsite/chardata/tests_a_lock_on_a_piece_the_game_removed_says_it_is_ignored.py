# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import pickle

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.closest_set import locked_piece_notes
from chardata.inclusions_view import lock_section_state
from chardata.models import Char
from fashionistapulp.structure import get_structure, set_current_game_version

NOTE = 'Still locked, but this piece is no longer in the game: the optimizer ignores this lock.'


class ALockOnAPieceTheGameRemovedSaysItIsIgnoredTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('touch')
        self.structure = get_structure('touch')

    def _build(self, **locks):
        return Char.objects.create(
            owner=User.objects.create_user('zed'), name='Locked', char_name='locked', char_class='Cra',
            char_build='', level=200, game_version='touch', minimum_stats=pickle.dumps({}), minimum_crits=b'',
            stats_weight=pickle.dumps({'vit': 1.0}), inclusions=pickle.dumps(locks), link_shared=False)

    def test_the_note_stands_on_the_removed_piece_only(self):
        removed = self.structure.get_item_by_ankama_id(23853)
        live = next(item for item in self.structure.get_available_items_list()
                    if self.structure.get_type_name_by_id(item.type) == 'Hat')
        self.assertTrue(removed.removed)
        char = self._build(pet=removed.id, hat=live.id)
        self.assertEqual({'pet': {'text': NOTE, 'locked': True}}, lock_section_state(char)['notes'])
        self.assertEqual([('', live.name), (NOTE, removed.name)],
                         sorted((note['reasons'], note['name']) for note in locked_piece_notes(char)))
