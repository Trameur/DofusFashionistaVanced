from django.test import TestCase

from chardata import proof
from chardata.options import set_setup_choices
from chardata.presets import WEIGHTS_ONLY_OPTION
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _outcome


class NamedPieceProofTests(_FlowMixin, TestCase):
    version = 'dofus2'
    prefix = '/dofus2'

    def test_only_a_rename_that_changes_piece_eligibility_retires_the_proof(self):
        for before, after, scope in (
                ('Kevin', ' SILAISIE', proof.CHANGED),
                ('Silaisie', 'Kevin', proof.CHANGED),
                ('Silaisie', ' SILAISIE', proof.HOLDS),
                ('Kevin', 'Mallow', proof.HOLDS)):
            with self.subTest(before=before, after=after):
                char = self.build()
                char.char_name = before
                char.save()
                set_setup_choices(char, {WEIGHTS_ONLY_OPTION: True})
                self.solve(char, _outcome(self.hat, 1000.0, proven=True))
                minimal = self.minimal(char)
                self.assertEqual(proof.HOLDS, proof.proof_scope(char, minimal))
                char.char_name = after
                char.save()
                self.assertEqual(scope, proof.proof_scope(char, minimal))
