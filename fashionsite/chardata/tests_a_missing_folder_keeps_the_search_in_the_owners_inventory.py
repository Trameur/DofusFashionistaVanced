import pickle
import re
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase

from chardata import fashion_action, wakfu_build_tools, wakfu_search
from chardata.char_blobs import read_char_blob
from chardata.models import InventoryFolder, InventoryItem
from chardata.options_view import inventory_source_context, options_state, parse_inventory_options
from chardata.tests_the_swap_list_ranks_the_best_dracorune_copy_that_scores_higher import a_char
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import make_char
from fashionistapulp.structure import get_structure, set_current_game_version


def saved_options(char):
    return read_char_blob(char.options, {}, 'options', char)


class MissingFolderTests(TestCase):

    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user('birch', password='workshop')
        self.other = users.create_user('willow', password='workshop')
        self.request = RequestFactory().get('/')
        self.request.user = self.owner
        self.client.force_login(self.owner)
        self.addCleanup(set_current_game_version, 'dofus3')

    def check_restriction(self, char, allowed, shown):
        version = char.game_version
        own = InventoryFolder.objects.create(user=self.owner, game_version=version, name='Stock')
        lost = InventoryFolder.objects.create(user=self.owner, game_version=version, name='Gone')
        foreign = InventoryFolder.objects.create(user=self.other, game_version=version, name='Private')
        InventoryItem.objects.create(folder=own, item_id=910001)
        InventoryItem.objects.create(folder=foreign, item_id=910002)
        for folder in (lost, foreign):
            with self.subTest(version=version, folder=folder.name):
                saved = dict(saved_options(char), inventory_mode='only',
                             inventory_folder=folder.pk)
                char.options = pickle.dumps(saved)
                char.save(update_fields=['options'])
                if folder == lost:
                    lost.delete()
                self.assertEqual({910001}, allowed())
                shown()
                char.refresh_from_db()
                self.assertEqual(saved, saved_options(char))
        char.options = pickle.dumps(dict(saved_options(char), inventory_folder=own.pk))
        own.items.all().delete()
        empty_folder = allowed()
        char.refresh_from_db()
        self.assertEqual(set(), empty_folder)
        self.assertEqual(empty_folder, allowed())

    def test_dofus_uses_the_remaining_owned_pieces_and_reports_the_effective_source(self):
        set_current_game_version('dofus3')
        char = a_char(self.owner, {}, 'dofus3')
        self.request.game_version = char.game_version
        structure = get_structure()
        pieces = [SimpleNamespace(id=ident, type=structure.get_type_id_by_name('Hat'),
                                  dofus_touch=False, or_name=str(ident))
                  for ident in (910001, 910002, 910003)]

        def allowed():
            with patch.object(structure, 'get_concatenated_items_lists', return_value=pieces):
                solve_input = fashion_action._model_input(self.request, char, {}, base_rows=[])
            return {piece.id for piece in pieces} - solve_input.forbidden_equips

        def shown():
            context = inventory_source_context(self.request, char)
            self.assertEqual(('only', None),
                             (context['inventory_mode'], context['selected_inventory_folder']))
            state = options_state(char)
            self.assertEqual(('only', None), (state['inventory_mode'], state['inventory_folder']))
            page = self.client.get('/project/%d/' % char.pk).content.decode()
            source = page[page.index('name="inventory_folder"'):]
            chosen = re.findall(r'<option[^>]*selected[^>]*>([^<]*)', source[:source.index('</select>')])
            self.assertEqual(['My Inventory'], chosen)

        self.check_restriction(char, allowed, shown)

    def test_the_whole_inventory_is_saved_again_by_its_owner_only(self):
        char = a_char(self.owner, {}, 'dofus3')
        char.options = pickle.dumps(dict(saved_options(char), inventory_mode='only'))
        for user, source in ((self.owner, ('only', None)), (self.other, ('all', None)),
                             (AnonymousUser(), ('all', None))):
            request = RequestFactory().post('/', {'inventory_mode': 'only', 'inventory_folder': ''})
            request.user = user
            with self.subTest(user=str(user)):
                posted = {}
                parse_inventory_options(request, char, posted)
                self.assertEqual(source, (posted['inventory_mode'], posted.get('inventory_folder')))

    def test_wakfu_uses_the_remaining_owned_pieces_and_reports_the_effective_source(self):
        char = make_char(self.owner)
        self.request.game_version = char.game_version
        structure = get_structure('wakfu')
        pieces = [SimpleNamespace(id=ident, rarity=3, flags=(), level=60, type=1)
                  for ident in (910001, 910002, 910003)]

        def allowed():
            with patch.object(structure, 'get_items_list', return_value=pieces):
                search = wakfu_search.Search(char)
            return {piece.id for piece in pieces} - set(search.arguments['forbidden'])

        def shown():
            context = wakfu_build_tools.piece_source(self.request, char)
            self.assertTrue(context['whole_inventory'])
            self.assertIsNone(context['inventory_folder'])
            with wakfu_flag(True):
                form = render_to_string('chardata/wakfu/piece_source.html',
                                        dict(context, char_id=char.pk), self.request)
            self.assertIn('<option value="only" selected>Only items from my inventory</option>', form)

        self.check_restriction(char, allowed, shown)
