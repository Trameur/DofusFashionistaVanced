import pickle

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import Char, SolutionGeneration


class UnavailableGenerationTests(TestCase):

    def test_empty_and_unreadable_generations_return_404_to_the_owner(self):
        owner = User.objects.create_user('history-reader')
        self.client.force_login(owner)
        char = Char.objects.create(
            owner=owner, name='Spare set', char_class='Iop', char_build='Str', level=60,
            minimal_solution=b'', link_shared=False)
        for blob in (pickle.dumps({}), pickle.dumps(False), pickle.dumps(None), b'not a pickle'):
            with self.subTest(blob=blob):
                generation = SolutionGeneration.objects.create(char=char, minimal_solution=blob)
                response = self.client.get('/solutiongeneration/%d/%d/' % (char.pk, generation.pk))
                self.assertEqual(404, response.status_code)
