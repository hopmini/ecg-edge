"""Run with python3 -m unittest tests.test_bootstrap; never installs OS packages."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.getuid() != 0 and Path('/etc/os-release').is_file()
                     and 'VERSION_ID="24.04"' in Path('/etc/os-release').read_text()
                     and 'ID=ubuntu' in Path('/etc/os-release').read_text(), 'Ubuntu 24.04 non-root installer')
class BootstrapTest(unittest.TestCase):
    def test_only_missing_packages_require_sudo(self):
        source = Path(__file__).resolve().parents[1] / 'run.sh'
        subprocess.run(['bash', '-n', str(source)], check=True)
        for missing in (False, True):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                shutil.copy(source, root / 'run.sh')
                binaries = root / 'bin'
                binaries.mkdir()
                commands = {
                    'dpkg-query': '''#!/bin/bash
if [[ $ECG_MISSING == 1 && ${@: -1} == redis-server ]]; then exit 1; fi
printf 'install ok installed'
''',
                    'sudo': '#!/bin/bash\nprintf "%s\\n" "$*" >> "$ECG_APT_LOG"\n',
                    # Stop before creating a venv, touching PostgreSQL or launching services.
                    'python3.12': '#!/bin/bash\nexit 42\n',
                }
                for name, text in commands.items():
                    path = binaries / name
                    path.write_text(text)
                    path.chmod(0o700)
                log = root / 'apt-calls'
                result = subprocess.run(['bash', 'run.sh'], cwd=root, capture_output=True, text=True,
                    env={**os.environ, 'PATH': str(binaries)+':'+os.environ['PATH'],
                         'ECG_MISSING': str(int(missing)), 'ECG_APT_LOG': str(log)})
                self.assertEqual(result.returncode, 42, result.stderr)
                self.assertEqual(log.read_text().splitlines() if log.exists() else [],
                    ['apt-get update', 'apt-get install -y --no-install-recommends redis-server'] if missing else [])


if __name__ == '__main__':
    unittest.main()
