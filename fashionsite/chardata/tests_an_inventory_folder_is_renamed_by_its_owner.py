# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An inventory folder takes the name its owner gives it, under the rules of a new folder, and stays the source of the builds that use it."""
import re
from html import unescape
from pathlib import Path
from unittest import skipIf

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata.inventory_view import LOCALIZED_UI
from chardata.models import InventoryFolder, InventoryItem
from chardata.node_for_tests import NODE, run_node
from chardata.options import set_setup_choices
from chardata.tests_the_build_details_page_edits_the_stored_options import _EditPage, drawn
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import ResultPageCase
from fashionistapulp.game_versions import GAME_VERSIONS

RENAME = '/inventory/folder/rename/'


class RenamedFolderTests(TestCase):

    def setUp(self):
        self.enterContext(wakfu_flag(True))
        self.owner = User.objects.create_user('renamer', password='pw')
        self.client.force_login(self.owner)
        self.folder = self.folder_of(self.owner)

    def folder_of(self, user, name='Bank', version='dofus3'):
        return InventoryFolder.objects.create(user=user, name=name, game_version=version)

    def rename(self, name, folder=None, prefix='', **options):
        folder = folder or self.folder
        answer = self.client.post(prefix + RENAME, {'folder_id': folder.id, 'name': name}, **options)
        return answer, InventoryFolder.objects.get(pk=folder.pk).name

    def test_every_version_renames_its_folder_and_keeps_the_pieces(self):
        for version, game in GAME_VERSIONS.items():
            prefix = game.prefix and '/' + game.prefix
            with self.subTest(version=version):
                folder = self.folder_of(self.owner, 'Old', version)
                piece = InventoryItem.objects.create(folder=folder, item_id=1, custom_stats='{"vit": 7}')
                page = self.client.get(prefix + '/inventory/?folder=%d' % folder.id)
                self.assertContains(page, 'action="%s"' % (prefix + RENAME))
                self.assertContains(page, 'value="Old"')
                answer, name = self.rename('Fresh', folder, prefix, follow=True)
                self.assertEqual('Fresh', name)
                self.assertEqual(folder.id, answer.context['selected_folder'].id)
                self.assertContains(answer, 'value="Fresh"')
                piece.refresh_from_db()
                self.assertEqual((folder.id, '{"vit": 7}'), (piece.folder_id, piece.custom_stats))

    def test_the_folder_of_someone_else_keeps_its_name(self):
        theirs = self.folder_of(User.objects.create_user('neighbour', password='pw'))
        answer, name = self.rename('Mine', theirs)
        self.assertEqual((302, 'Bank'), (answer.status_code, name))

    def test_a_folder_keeps_its_name_from_another_version(self):
        for prefix in ('/retro', '/wakfu'):
            with self.subTest(prefix=prefix):
                answer, name = self.rename('Moved', prefix=prefix)
                self.assertEqual((302, 'Bank'), (answer.status_code, name))

    def test_a_guest_is_sent_to_the_login_page(self):
        self.client.logout()
        answer, name = self.rename('Guest')
        self.assertEqual('Bank', name)
        self.assertIn('login', answer['Location'])

    def test_a_form_without_its_token_and_a_plain_visit_change_nothing(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.owner)
        fields = {'folder_id': self.folder.id, 'name': 'Forged'}
        self.assertEqual(403, strict.post(RENAME, fields).status_code)
        self.assertEqual(405, self.client.get(RENAME, fields).status_code)
        self.folder.refresh_from_db()
        self.assertEqual('Bank', self.folder.name)

    def test_names_follow_the_rules_of_a_new_folder(self):
        for typed in ('  Vault  ', 'x' * 60, 'y' * 49 + ' z', '<b>&"'):
            with self.subTest(typed=typed):
                self.client.post('/retro/inventory/folder/add/', {'name': typed})
                created = InventoryFolder.objects.filter(game_version='retro').latest('id').name
                self.assertEqual(created, self.rename(typed)[1])
                self.assertLessEqual(len(created), 50)

    def test_an_empty_name_changes_nothing(self):
        for typed in ('', '   '):
            answer, name = self.rename(typed)
            self.assertEqual((302, 'Bank'), (answer.status_code, name))

    def test_an_unknown_folder_is_answered(self):
        for ident in ('', 'abc', '0', '99999999'):
            self.assertEqual(302, self.client.post(RENAME, {'folder_id': ident, 'name': 'Any'}).status_code)

    def test_its_own_name_is_accepted_and_the_name_of_another_folder_is_refused_in_words(self):
        self.folder_of(self.owner, 'Taken')
        for language, text in LOCALIZED_UI.items():
            for game in ('', '/wakfu'):
                with self.subTest(language=language, game=game):
                    if game:
                        self.folder_of(self.owner, 'Taken ' + language, 'wakfu')
                    folder = self.folder_of(self.owner, 'Mine ' + language, 'wakfu') if game else self.folder
                    typed = 'Taken ' + language if game else 'Taken'
                    prefix = ('' if language == 'en' else '/' + language) + game
                    answer, name = self.rename(typed, folder, prefix, follow=True)
                    self.assertEqual(folder.name, name)
                    self.assertIn(text['folder_name_taken'] % {'name': typed},
                                  unescape(answer.content.decode('utf-8')))
        answer, name = self.rename('Bank', follow=True)
        self.assertEqual('Bank', name)
        self.assertNotContains(answer, 'class="inv-notice"')


class ABuildKeepsItsRenamedFolderTests(_EditPage):

    def test_the_setup_page_shows_the_new_name_still_chosen(self):
        char = self.create('dofus3')
        folder = InventoryFolder.objects.create(user=self.owner, name='Before', game_version='dofus3')
        set_setup_choices(char, {'inventory_mode': 'only', 'inventory_folder': folder.id})
        char.save()
        self.client.post(RENAME, {'folder_id': folder.id, 'name': 'After'})
        page = self.client.get('/project/%d/' % char.pk).content.decode('utf-8')
        self.assertEqual(str(folder.id), drawn(page)['inventory_folder'])
        self.assertIn('>After (0)</option>', page)
        self.assertNotIn('>Before (', page)
        self.assertEqual(folder.id, self.options(char)['inventory_folder'])


class AWakfuBuildKeepsItsRenamedFolderTests(ResultPageCase):

    def test_the_build_page_shows_the_new_name_still_chosen(self):
        folder = InventoryFolder.objects.create(user=self.owner, name='Before', game_version='wakfu')
        self.client.post(self.path('piecesource'), {'folder': folder.id})
        self.client.post('/wakfu' + RENAME, {'folder_id': folder.id, 'name': 'After'})
        page = self.client.get(self.path('solution'))
        self.assertEqual((folder.id, 'After'), (
            page.context['inventory_folder'], page.context['inventory_folder_name']))


@skipIf(NODE is None, 'node is not installed')
class TheRenameFormOpensInPlaceTests(TestCase):

    def test_escape_and_cancel_close_the_form_and_give_the_focus_back(self):
        script = (Path(__file__).parent / 'static/chardata/inventory-folder.js').read_text(encoding='utf-8')
        self.assertEqual([[True, 'new-name', 'Bank'], [False, 'rename', 'false'], [True, 'new-name', 'Bank'],
                          [False, 'rename', 'false']], run_node("""
            var made = {}, focused = '', opened = false;
            function part(id) {
                return made[id] = made[id] || {
                    events: {}, attributes: {}, value: 'Bank', defaultValue: 'Bank',
                    classList: {toggle: function (name, on) { opened = on; }},
                    addEventListener: function (name, run) { this.events[name] = run; },
                    setAttribute: function (name, value) { this.attributes[name] = value; },
                    focus: function () { focused = id; }, select: function () {}};
            }
            var document = {getElementById: function (id) { return part(id.replace('inv-folder-', '')); }};
            new Function('document', process.argv[1])(document);
            var seen = [], opener = part('rename');
            function note(last) { seen.push([opened, focused, last]); }
            opener.events.click();
            note(part('new-name').value);
            part('new-name').value = 'typed';
            part('rename-form').events.keydown({key: 'Escape'});
            note(opener.attributes['aria-expanded']);
            opener.events.click();
            note(part('new-name').value);
            part('rename-cancel').events.click();
            note(opener.attributes['aria-expanded']);
            console.log(JSON.stringify(seen));
        """, script, {}))

    def test_the_closed_form_keeps_its_room_and_leaves_the_keyboard_path(self):
        css = (Path(__file__).parent / 'static/chardata/inventory.css').read_text(encoding='utf-8')
        hidden = re.search(r'\.inv-folder-tools:not\(\.inv-renaming\) > \.inv-folder-rename,\s*'
                           r'\.inv-folder-tools\.inv-renaming > \.inv-folder-closed \{(.*?)\}', css, re.S)
        self.assertEqual('visibility: hidden;', hidden.group(1).strip())
        self.assertRegex(css, r'\.inv-folder-tools > \* \{\s*grid-area: 1 / 1;')
