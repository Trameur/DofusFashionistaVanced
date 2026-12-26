import pickle

from django.test import TestCase

from chardata.models import Char
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (
    ASKED_VITALITY, _BuildMixin, _Clock, _ElasticModel)
from chardata.tests_an_edit_never_undoes_another_made_meanwhile import _TwoRequests


class KeepClosestTests(_BuildMixin, TestCase):
    before_the_lock = _TwoRequests.before_the_lock

    def test_a_change_just_before_the_lock_expires_the_offer(self):
        char = self.build()
        elastic = _ElasticModel(_Clock(), [(4, 'Optimal'), (3, 'Optimal')], [self.hat.id])
        self.solve_to_failure(char, elastic)
        self.assertEqual('found', self.entry(char)['state'])
        before = bytes(char.minimal_solution or b'')

        def edit():
            Char.objects.filter(pk=char.pk).update(
                minimum_stats=pickle.dumps({'Vitality': ASKED_VITALITY + 1}))

        with self.before_the_lock(edit):
            response = self.client.post('/keepclosest/%d/' % char.pk)
        self.assertEqual('/infeasible/%d/?gone=1' % char.pk, response.url)
        char.refresh_from_db()
        self.assertEqual(before, bytes(char.minimal_solution or b''))
