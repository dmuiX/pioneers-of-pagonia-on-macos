#!/usr/bin/env python3
"""Exercise PAGONIA_BUILD_ID validation and require_game_hash enforcement."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/install-pagonia-gptk4b3.sh'


class BuildIdOverrideTests(unittest.TestCase):
    def _extract_hash_helpers(self):
        source = SCRIPT.read_text()
        start = source.index('sha256() {')
        end = source.index('verify_archive_layout() {', start)
        return source[start:end]

    def test_rejects_non_numeric_build_id(self):
        for bad in ('abc', ' 25784167', '25784167 ', '25784167;id', '12.34'):
            env = {**os.environ, 'PAGONIA_BUILD_ID': bad}
            result = subprocess.run(
                ['bash', str(SCRIPT), '--no-launch'],
                env=env,
                capture_output=True,
                text=True,
                timeout=5,
            )
            self.assertEqual(result.returncode, 2, f'{bad!r}: {result.stderr}')
            self.assertIn('PAGONIA_BUILD_ID must be a numeric Steam build ID', result.stderr)

    def test_help_still_works_with_invalid_build_id(self):
        env = {**os.environ, 'PAGONIA_BUILD_ID': 'not-a-number'}
        result = subprocess.run(
            ['bash', str(SCRIPT), '--help'],
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Usage: install-pagonia-gptk4b3.sh', result.stdout)

    def _run_require_game_hash(self, build_id_env):
        helpers = self._extract_hash_helpers()
        with tempfile.TemporaryDirectory() as directory:
            sample = Path(directory) / 'game.exe'
            sample.write_bytes(b'modified-binary')
            prelude = (
                'set -euo pipefail\n'
                "PINNED_BUILD_ID='25784167'\n"
                'EXPECTED_BUILD_ID=${PAGONIA_BUILD_ID:-$PINNED_BUILD_ID}\n'
            )
            body = f'{prelude}{helpers}\nrequire_game_hash "$1" "$2"\n'
            env = {k: v for k, v in os.environ.items() if k != 'PAGONIA_BUILD_ID'}
            if build_id_env is not None:
                env['PAGONIA_BUILD_ID'] = build_id_env
            return subprocess.run(
                ['bash', '-c', body, 'test', str(sample), '0' * 64],
                env=env,
                capture_output=True,
                text=True,
                timeout=5,
            )

    def test_pinned_build_enforces_hash_when_unset(self):
        result = self._run_require_game_hash(None)
        self.assertEqual(result.returncode, 1)
        self.assertIn('ERROR: Unexpected hash', result.stderr)

    def test_pinned_build_still_enforces_hash_when_explicitly_set(self):
        result = self._run_require_game_hash('25784167')
        self.assertEqual(result.returncode, 1)
        self.assertIn('ERROR: Unexpected hash', result.stderr)

    def test_unverified_build_override_warns_instead_of_failing(self):
        result = self._run_require_game_hash('25999999')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('WARNING: Unverified game build 25999999', result.stderr)


if __name__ == '__main__':
    unittest.main()
