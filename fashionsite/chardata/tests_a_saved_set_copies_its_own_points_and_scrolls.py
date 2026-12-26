import pickle

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import Char, CharBaseStats, SolutionGeneration
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.modelresult import ModelResultMinimal


class _SavedSetCopy:

    def setUp(self):
        owner = User.objects.create_user('paper-set-owner')
        self.client.force_login(owner)
        self.char = Char.objects.create(
            owner=owner, name='Paper Set', char_name='Paper Set',
            char_class='Iop', char_build='Str', level=60, link_shared=False)
        CharBaseStats.objects.create(
            char=self.char, stat='Vitality', total_value=120, scrolled_value=30)

    def copied_text(self, spent, vitality, saved_options=None, saved_level=60):
        points = {key: 0 for _, key in STATS_NAMES}
        points['vit'] = spent
        base = {name: 0 for name, _ in STATS_NAMES}
        base['Vitality'] = vitality
        saved_input = {
            'origin': 'generated', 'base_stats_by_attr': base, 'locked_equips': {},
        }
        if saved_options is not None:
            saved_input['options'] = saved_options
        if saved_level is not None:
            saved_input['char_level'] = saved_level
        generation = SolutionGeneration.objects.create(
            char=self.char, minimal_solution=pickle.dumps(ModelResultMinimal({}, saved_input, points)))
        self.char.level = 120
        self.char.gender = 1
        self.char.options = pickle.dumps({'mp_exo': True})
        current_input = dict(saved_input, char_level=120, options={'mp_exo': True})
        self.char.minimal_solution = pickle.dumps(ModelResultMinimal({}, current_input, points))
        self.char.save(update_fields=['level', 'gender', 'options', 'minimal_solution'])
        response = self.client.get('/solutiongeneration/%d/%d/' % (self.char.pk, generation.pk),
                                   HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, response.status_code)
        self.assertContains(response, 'id="build_share_text"')
        return response.context['share_text'].splitlines()


class SavedSetCopyTests(_SavedSetCopy, TestCase):

    def test_copy_uses_the_saved_spent_points_and_scrolls(self):
        lines = self.copied_text(spent=60, vitality=25)
        self.assertIn('Points: Vitality 60', lines)
        scrolls = next(line for line in lines if line.startswith('Scrolls: '))
        self.assertIn('Vitality 25', scrolls)
        self.assertNotIn('Vitality 30', scrolls)

    def test_copy_omits_the_split_if_only_the_old_total_is_known(self):
        lines = self.copied_text(spent=0, vitality=85)
        self.assertFalse(any(line.startswith(('Points: ', 'Scrolls: ')) for line in lines))
