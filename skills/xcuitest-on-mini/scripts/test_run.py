"""Tests for run.sh's host selection, with ssh/scp stubbed. Run: python3 test_run.py"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

RUN = Path(__file__).with_name("run.sh")

# Logs the target, and fails like a real connection failure for hosts in $DOWN.
# Reports xcodebuild as already running, so a run stops before it copies files.
SSH_STUB = """#!/bin/bash
for arg in "$@"; do
  case "$arg" in *@*) host="${arg#*@}"; break ;; esac
done
echo "$host" >> "$SSH_LOG"
case " $DOWN " in *" $host "*) exit 255 ;; esac
exit 0
"""


class HostSelection(unittest.TestCase):
    def run_script(self, down="", fallback="backup"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bin").mkdir()
            (root / "App.xcodeproj").mkdir()
            for name in ("ssh", "scp"):
                stub = root / "bin" / name
                stub.write_text(SSH_STUB)
                stub.chmod(0o755)
            log = root / "ssh.log"
            env = {
                **os.environ,
                "PATH": f"{root / 'bin'}:{os.environ['PATH']}",
                "SSH_LOG": str(log),
                "DOWN": down,
                "XCUITEST_ON_MINI_HOST": "main",
                "XCUITEST_ON_MINI_FALLBACK_HOST": fallback,
            }
            result = subprocess.run(
                ["bash", str(RUN)], cwd=root, env=env, capture_output=True, text=True
            )
            return result, log.read_text().split()

    def test_uses_main_host_when_it_answers(self):
        result, hosts = self.run_script()
        self.assertEqual(hosts, ["main", "main"])
        self.assertIn("already running on main", result.stderr)

    def test_falls_back_when_main_host_is_down(self):
        result, hosts = self.run_script(down="main")
        self.assertEqual(hosts, ["main", "backup", "backup"])
        self.assertIn("already running on backup", result.stderr)

    def test_fails_when_both_are_down(self):
        result, hosts = self.run_script(down="main backup")
        self.assertEqual(hosts, ["main", "backup"])
        self.assertEqual(result.returncode, 1)
        self.assertIn("can't connect to main or backup", result.stderr)

    def test_fails_without_a_fallback(self):
        result, hosts = self.run_script(down="main", fallback="")
        self.assertEqual(hosts, ["main"])
        self.assertEqual(result.returncode, 1)
        self.assertIn("XCUITEST_ON_MINI_FALLBACK_HOST", result.stderr)


if __name__ == "__main__":
    unittest.main()
