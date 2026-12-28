from django.test import RequestFactory

from chardata.coaching_view import create_build
from chardata.fashionista_build import MAX_LEVEL
from chardata.nl_parser import parse_build_request
from chardata.tests_the_build_details_page_edits_the_stored_options import _EditPage
from fashionistapulp.structure import set_current_game_version


class DofusLevelTests(_EditPage):

    def test_a_labelled_level_is_clamped_and_an_unusable_bare_number_is_skipped(self):
        for version in ('retro', 'touch', 'dofus2', 'dofus3', 'beta'):
            with self.subTest(version=version):
                stated = parse_build_request('Iop earth level 230', version)
                self.assertEqual((MAX_LEVEL, True), (stated['level'], stated['matched_level']))
                bare = parse_build_request('Iop earth 201', version)
                self.assertEqual((MAX_LEVEL, False), (bare['level'], bare['matched_level']))
                self.assertEqual(84, parse_build_request('Iop 230 earth 84', version)['level'])

    def test_creation_clamps_the_level_even_without_the_parser(self):
        request = RequestFactory().post('/')
        request.user = self.owner
        for version in ('retro', 'touch'):
            with self.subTest(version=version):
                set_current_game_version(version)
                char = create_build(request, 'Iop', 230, {'str'}, version)
                self.assertEqual(MAX_LEVEL, self.reload(char).level)
                self.assertEqual(MAX_LEVEL, self.create(version, 201).level)

    def test_opening_an_old_build_leaves_it_alone_and_a_level_edit_is_capped(self):
        char = self.create('touch', 80)
        char.level = 215
        char.save(update_fields=['level'])
        self.edit_page(char)
        self.assertEqual(215, self.reload(char).level)
        self.save(char, [], level=230)
        self.assertEqual(MAX_LEVEL, self.reload(char).level)
