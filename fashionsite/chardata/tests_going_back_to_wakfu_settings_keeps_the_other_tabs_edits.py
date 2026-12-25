# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from bs4 import BeautifulSoup

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata import wakfu_build_options
from chardata.models import Char
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import ResultPageCase


class GoingBackToWakfuSettingsTests(ResultPageCase):
    def baseline(self, url):
        form = BeautifulSoup(self.text(url), 'html.parser').find(id='wakfu-form')
        return form.find('input', attrs={'name': 'baseline'})

    def test_only_a_submitted_form_is_refreshed_on_return(self):
        source = scripts._read('static', 'chardata', 'wakfu-setup.js')
        seen = scripts.FailedChangeTests._node(
            self, scripts._function(source, 'refreshSubmittedSetup') + """
            var on = {}, visits = [], baseline = {value: 'signed', dataset: {setup: '/again/'}};
            var form = {querySelector: function() { return baseline; },
                        addEventListener: function(name, fn) { on[name] = fn; }};
            var window = {addEventListener: form.addEventListener,
                          location: {replace: function(url) { visits.push(url); }}};
            refreshSubmittedSetup();
            on.pageshow({persisted: true});
            on.submit();
            on.pageshow({persisted: true});
            console.log(JSON.stringify([baseline.value, visits]));""")
        self.assertEqual(['signed', ['/again/']], seen)

    def test_the_returned_page_can_undo_a_minimum_without_undoing_another_edit(self):
        field = self.baseline(self.path('project'))
        form = wakfu_form(project='Braise', charname='Braise', baseline=field['value'], min_wp='3')
        self.assertEqual(302, self.client.post(self.path('saveproject'), form).status_code)
        fresh = self.baseline(field['data-setup'])
        self.assertNotEqual(field['value'], fresh['value'])
        head, belt = (self.stored.item_per_slot[slot] for slot in ('HEAD', 'BELT'))
        self.char.refresh_from_db()
        wakfu_build_options.change(self.char, locked=((head, 'HEAD'),), forbidden=(belt,))
        Char.objects.filter(pk=self.char.pk).update(name='Cinder', char_name='Ash')
        form.update(baseline=fresh['value'], min_wp='', budget='realistic')
        self.assertEqual(302, self.client.post(self.path('saveproject'), form).status_code)
        saved = self.choices()
        self.assertEqual(('Cinder', 'Ash'), (self.char.name, self.char.char_name))
        self.assertEqual((((head, 'HEAD'),), (belt,)), (saved.locked, saved.forbidden))
        self.assertEqual(({}, 'realistic'), (saved.minimums, saved.budget))
