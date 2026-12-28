import json
from types import SimpleNamespace
from unittest import skipIf
from unittest.mock import patch

from bs4 import BeautifulSoup

from chardata import wakfu_build_file, wakfu_build_options as options, wakfu_encyclopedia_data
from chardata.models import Char
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import BROWSER
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char
from fashionistapulp import wakfu_sublimations
from fashionistapulp.structure import get_structure

FIRST, SECOND, REMOVED = 99000001, 99000002, 99000003


class WakfuLocksTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.char = make_char(self.owner)
        structure = get_structure('wakfu')
        head = next(key for key, slot in structure.get_type_positions() if slot == 'HEAD')
        hats = [SimpleNamespace(id=key, type=head, name=name, localized_names={}, flags=(),
                                level=30, rarity=3, removed=key == REMOVED)
                for key, name in ((FIRST, 'Dawn'), (SECOND, 'Dusk'), (REMOVED, 'Mist'))]
        index = SimpleNamespace(items=hats[:2], rarities=[(3, 'Rare')])
        for change in (patch.dict(structure.items_dict, {hat.id: hat for hat in hats}),
                       patch.object(structure, 'items_list', structure.items_list + hats),
                       patch.object(wakfu_encyclopedia_data, 'index', return_value=index)):
            change.start()
            self.addCleanup(change.stop)

    def form(self, html):
        return BeautifulSoup(html, 'html.parser').select_one('#wakfu-form')

    def test_a_removed_lock_can_be_unticked_without_a_result(self):
        options.change(self.char, locked=((REMOVED, 'HEAD'),))
        form = self.form(self.text(self.path('project')))
        box = form.select_one('input[name=locked][checked]')
        self.assertEqual(str(REMOVED), box['value'])
        self.assertIn('Mist', box.parent.get_text())
        kept = self.client.post(self.path('saveproject'), wakfu_form(
            baseline=form.select_one('[name=baseline]')['value'], locked=[str(REMOVED)]))
        self.assertEqual(302, kept.status_code)
        self.assertEqual(((REMOVED, 'HEAD'),), self.choices().locked)
        form = self.form(self.text(self.path('project')))
        response = self.client.post(self.path('saveproject'), wakfu_form(
            baseline=form.select_one('[name=baseline]')['value']))
        self.assertEqual(302, response.status_code)
        self.assertEqual((), self.choices().locked)

    def test_a_stale_creation_drops_only_the_removed_lock_and_warns(self):
        response = self.client.post('/wakfu/createproject/', wakfu_form(
            project='Sunrise', locked=[str(FIRST), str(REMOVED)]))
        self.assertEqual(302, response.status_code)
        made = Char.objects.get(owner=self.owner, name='Sunrise')
        self.assertEqual(((FIRST, None),), options.read(made).locked)
        self.assertIn('This item is no longer in the game.', self.text(self.path('project', made)))

    def test_a_stale_setting_cannot_add_a_removed_lock(self):
        token = self.form(self.text(self.path('project'))).select_one('[name=baseline]')['value']
        response = self.client.post(self.path('saveproject'), wakfu_form(
            baseline=token, locked=[str(REMOVED)], project='Sunset'))
        self.assertEqual(302, response.status_code)
        self.assertEqual((), self.choices().locked)
        self.assertEqual('Sunset', self.char.name)

    def test_a_file_leaves_out_a_removed_lock_and_reports_the_loss(self):
        payload = wakfu_build_file.export_build(self.char)
        payload['choices']['locked'] = [[REMOVED, 'HEAD'], [FIRST, None]]
        reading = wakfu_build_file.read(json.dumps(payload))
        self.assertEqual([], reading.problems)
        self.assertEqual(((FIRST, None),), reading.choices.locked)
        self.assertIn('choices', reading.warnings)

    @skipIf(wakfu_sublimations.load() is None, 'Wakfu file import needs the special items')
    def test_a_confirmed_file_also_warns_after_the_redirect(self):
        payload = wakfu_build_file.export_build(self.char)
        payload['name'] = 'Evening'
        payload['choices']['locked'] = [[REMOVED, None]]
        response = self.client.post('/wakfu/import/text/', {
            'text': json.dumps(payload), 'confirm': '1'}, HTTP_USER_AGENT=BROWSER)
        self.assertEqual(302, response.status_code)
        made = Char.objects.get(owner=self.owner, name='Evening')
        self.assertEqual((), options.read(made).locked)
        self.assertIn(str(wakfu_build_file.WARNINGS['choices']), self.text(self.path('project', made)))

    def test_a_result_checks_the_helmet_saved_while_it_waited_for_the_row(self):
        lock = Char.objects.select_for_update
        pending = [FIRST]

        def wait(*args, **kwargs):
            if pending:
                options.change(self.char, locked=((pending.pop(), None),))
            return lock(*args, **kwargs)

        with patch.object(Char.objects, 'select_for_update', side_effect=wait):
            response = self.client.post(self.path('setitemlocked'), {
                'locked': 'true', 'item_id': SECOND, 'slot': 'HEAD'})
        self.assertIn('done=lock_clash', response.url)
        self.assertEqual(((FIRST, None),), self.choices().locked)

    def test_the_retry_can_release_the_other_helmet_and_keep_the_typed_choices(self):
        token = self.form(self.text(self.path('project'))).select_one('[name=baseline]')['value']
        options.change(self.char, locked=((FIRST, None),))
        values = wakfu_form(baseline=token, locked=[str(SECOND)], project='Twilight', min_wp='4')
        refused = self.client.post(self.path('saveproject'), values)
        self.assertEqual(400, refused.status_code)
        form = self.form(refused.content)
        self.assertEqual({str(FIRST), str(SECOND)},
                         {box['value'] for box in form.select('input[name=locked][checked]')})
        self.assertEqual('Twilight', form.select_one('[name=project]')['value'])
        self.assertEqual('4', form.select_one('[name=min_wp]')['value'])
        values['baseline'] = form.select_one('[name=baseline]')['value']
        self.assertEqual(302, self.client.post(self.path('saveproject'), values).status_code)
        choices = self.choices()
        self.assertEqual(((SECOND, None),), choices.locked)
        self.assertEqual(('Twilight', 4), (self.char.name, choices.minimums['wp']))
