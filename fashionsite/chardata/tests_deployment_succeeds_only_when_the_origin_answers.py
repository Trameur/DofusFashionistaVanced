import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless

from django.test import TestCase

from chardata.tests_the_wakfu_data_pack_installs_whole_or_not_at_all import BASH


STUBS = r"""
DEPLOY_REEXECED=1
SECONDS=0
git() { exit 90; }
cmp() { return 0; }
sleep() { SECONDS=$((SECONDS + 601)); }
timeout() { shift 3; "$@"; }
docker() {
    case "$*" in
        inspect*) echo false ;;
        *"nginx touch "*) touch flag ;;
        *"nginx rm "*) [ "$mode" != stuck ] && rm -f flag ;;
        *"web curl "*) [ "$mode" != down ] ;;
        *) return 0 ;;
    esac
}
curl() {
    if [ -f flag ] || [ "$mode" = broken ]; then echo 503; else echo 200; fi
}
mode=$1
source ./deploy.sh
"""


@skipUnless(BASH, 'deploy.sh uses Bash')
class DeploymentTests(TestCase):
    def test_only_a_working_origin_reports_success(self):
        script = Path(__file__).resolve().parents[2] / 'deploy.sh'
        for mode in ('down', 'stuck', 'broken', 'ready'):
            with self.subTest(mode=mode), TemporaryDirectory() as folder:
                root = Path(folder)
                (root / 'deploy.sh').write_bytes(script.read_bytes())
                (root / '.env').write_text('MYSQL_ROOT_PASSWORD=pear\nDB_PASSWORD=plum\n')
                result = subprocess.run([BASH, '-c', STUBS, './deploy.sh', mode], cwd=root,
                                        capture_output=True, timeout=10, text=True)
                self.assertEqual(result.returncode == 0, mode == 'ready', result.stderr)
                self.assertEqual('>>> done' in result.stdout, mode == 'ready')
                self.assertEqual((root / 'flag').exists(), mode != 'ready')
