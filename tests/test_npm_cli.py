"""Exit codes of the npm wrapper: a child lost to a signal is a failure.

The real wrapper runs under node with real child processes. The download is
answered from ``FAKE_SCRIPT``, so nothing reaches the network.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "packages" / "npm" / "bin" / "anywhere-agents.js"
NODE = shutil.which("node")

PRELOAD = """
const https = require("https");
const { PassThrough } = require("stream");
https.get = (url, callback) => {
  const res = new PassThrough();
  res.statusCode = 200;
  res.headers = {};
  process.nextTick(() => { callback(res); res.end(process.env.FAKE_SCRIPT); });
  return { on() {} };
};
"""


@unittest.skipIf(os.name == "nt" or not NODE, "needs node and POSIX signals")
class NpmWrapperExitCodeTests(unittest.TestCase):
    CASES = (
        ("exit 0", 0),
        ("exit 3", 3),
        ("kill -TERM $$", 128 + 15),
        ("kill -KILL $$", 128 + 9),
    )

    def _wrapper(self, tmp: str, args: list[str], **env: str):
        preload = Path(tmp) / "preload.js"
        preload.write_text(PRELOAD, encoding="utf-8")
        return subprocess.run(
            [NODE, "-r", str(preload), str(WRAPPER), *args],
            cwd=tmp, env=dict(os.environ, HOME=tmp, **env),
            capture_output=True, text=True, timeout=60,
        )

    def test_bootstrap_child(self) -> None:
        for script, expected in self.CASES:
            with self.subTest(script), tempfile.TemporaryDirectory() as tmp:
                result = self._wrapper(tmp, [], FAKE_SCRIPT=script + "\n")
                self.assertEqual(result.returncode, expected, result.stderr)

    def test_delegated_python_child(self) -> None:
        for script, expected in self.CASES:
            with self.subTest(script), tempfile.TemporaryDirectory() as tmp:
                # Stands in for the Python entry point the wrapper delegates to.
                stub = Path(tmp) / "bin" / "anywhere-agents"
                stub.parent.mkdir()
                stub.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
                stub.chmod(0o755)
                result = self._wrapper(
                    tmp, ["pack", "list"],
                    PATH=str(stub.parent) + os.pathsep + os.environ["PATH"],
                )
                self.assertEqual(result.returncode, expected, result.stderr)


if __name__ == "__main__":
    unittest.main()
