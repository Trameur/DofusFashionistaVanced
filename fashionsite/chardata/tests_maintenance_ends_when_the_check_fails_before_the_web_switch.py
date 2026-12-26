import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless

from django.test import TestCase

from chardata.tests_deployment_succeeds_only_when_the_origin_answers import BASH, STUBS


@skipUnless(BASH, 'deploy.sh uses Bash')
class MaintenanceTests(TestCase):
    def test_only_a_failed_switch_keeps_maintenance(self):
        script = Path(__file__).resolve().parents[2] / 'deploy.sh'
        stubs = STUBS.replace('case "$*" in', '''case "$*" in
        *"up -d -t 120 web") touch switched; return 1 ;;''').replace(
            'curl() {', '''curl() {
    if [ "$mode" = timeout ]; then return 28; fi
    if [ "$mode" = unexpected ]; then echo 200; return; fi''')
        for mode in ('timeout', 'unexpected', 'switch'):
            with self.subTest(mode=mode), TemporaryDirectory(dir=script.parent) as folder:
                root = Path(folder)
                (root / 'deploy.sh').write_bytes(script.read_bytes())
                (root / '.env').write_text('MYSQL_ROOT_PASSWORD=pear\nDB_PASSWORD=plum\n')
                result = subprocess.run([BASH, '-c', stubs, './deploy.sh', mode], cwd=root,
                                        capture_output=True, timeout=10, text=True)
                self.assertNotEqual(0, result.returncode)
                self.assertIn('>>> enable maintenance page', result.stdout)
                self.assertEqual(mode == 'switch', (root / 'switched').exists())
                self.assertEqual(mode == 'switch', (root / 'flag').exists())
