from chardata.models import Char
from chardata.presets import version_class
from chardata.tests_the_build_details_page_edits_the_stored_options import _EditPage
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES


class SmartBuildClassTests(_EditPage):

    def test_the_confirmation_names_the_replacement_and_the_saved_build_uses_it(self):
        for version in ('touch', 'retro'):
            with self.subTest(version=version):
                fields = [('q', 'Forgelance 140 earth')]
                chosen = version_class('Forgelance', version)
                self.assertNotEqual('Forgelance', chosen)
                page = self.post(version, '/smartbuild/', fields)
                label = str(LOCALIZED_CHARACTER_CLASSES[chosen])
                self.assertEqual(label, page.context['interpretation']['class_name'])
                self.assertContains(page, 'Forgelance is unavailable in this version. We used %s instead.' % label)
                done = self.post(version, '/smartbuild/', fields + [('confirm', '1')])
                self.assertEqual(302, done.status_code)
                char = Char.objects.get(owner=self.owner, game_version=version)
                self.assertEqual(chosen, char.char_class)
                self.assertIn(label, char.name)
                self.assertNotIn('Forgelance', char.name)

    def test_an_available_class_needs_no_replacement_notice(self):
        page = self.post('retro', '/smartbuild/', [('q', 'Iop 140 earth')])
        self.assertEqual('Iop', page.context['interpretation']['class_name'])
        self.assertNotContains(page, 'is unavailable in this version')
