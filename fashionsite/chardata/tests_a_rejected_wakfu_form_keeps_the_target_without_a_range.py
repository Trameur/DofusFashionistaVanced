from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_build_options
from chardata.models import Char
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_form_for_tests import wakfu_form


class MissingRangeTests(TestCase):
    def setUp(self):
        cache.clear()
        flag = wakfu_flag(True)
        flag.__enter__()
        self.addCleanup(flag.__exit__, None, None, None)

    def rejected_target(self, form):
        page = self.client.post('/wakfu/createproject/', form)
        self.assertEqual(400, page.status_code)
        self.assertEqual({wakfu_build_options.REACH}, set(page.context['refusals']))
        self.assertFalse(Char.objects.exists())
        target, = [one['key'] for one in page.context['form']['targets'] if one['checked']]
        return target

    def test_correcting_only_the_range_creates_a_melee_area_iop(self):
        form = wakfu_form(level='245', reach=None, target='area')
        form['target'] = self.rejected_target(form)
        self.assertEqual('area', form['target'])
        form['reach'] = 'melee'
        self.assertEqual(302, self.client.post('/wakfu/createproject/', form).status_code)
        self.assertEqual('damage_melee_area', wakfu_build_options.read(Char.objects.get()).preset)

    def test_a_missing_or_single_target_keeps_single_selected(self):
        for target in (None, 'single'):
            self.assertEqual('single', self.rejected_target(wakfu_form(reach=None, target=target)))
