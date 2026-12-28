import json
import os
import subprocess
import sys

from django.test import SimpleTestCase

from chardata.tests_the_solver_cache_survives_a_restart import PULP


_SCRIPT = '''
import json
from fashionistapulp.model import ModelInput
from fashionistapulp.structure import set_current_game_version

set_current_game_version('dofus3')

def key(roll):
    model = ModelInput(200, {'Vitality': 100}, {'AP': 12}, {'hat': 42},
                       [], {'Vitality': 1}, {}, 'Cra', 5,
                       stat_overrides={42: {7: roll, 8: 10}})
    return model.cache_key()

print(json.dumps([key(23), key(24)]))
'''


class CustomRollCacheTests(SimpleTestCase):

    def keys(self, seed):
        result = subprocess.run([sys.executable, '-c', _SCRIPT], cwd=PULP,
                                env=dict(os.environ, PYTHONHASHSEED=seed),
                                capture_output=True, check=True, timeout=60)
        return json.loads(result.stdout.splitlines()[-1])

    def test_only_changing_the_roll_changes_the_key(self):
        first = self.keys('13')
        second = self.keys('37')
        self.assertEqual(first, second)
        self.assertNotEqual(first[0], first[1])
