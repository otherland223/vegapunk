import os
import pty
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class OpenTtyTest(unittest.TestCase):
    """open_tty works on a real pseudo terminal (Python 3.14 refuses open('/dev/tty', 'r+') in text mode)."""

    def test_round_trip_on_pty(self):
        code = ("import sys; sys.path.insert(0, %r)\n"
                "from factory.core.gates import open_tty\n"
                "with open_tty() as t:\n"
                "    t.write('prompt: '); t.flush()\n"
                "    line = t.readline().strip()\n"
                "    t.write('got=' + line + '\\n'); t.flush()\n") % str(ROOT)
        pid, fd = pty.fork()
        if pid == 0:
            os.execv(sys.executable, [sys.executable, "-I", "-c", code])
        out = b""
        while b"prompt: " not in out:
            out += os.read(fd, 1024)
        os.write(fd, b"z91\n")
        try:
            while b"got=" not in out or not out.rstrip().endswith(b"z91"):
                chunk = os.read(fd, 1024)
                if not chunk:
                    break
                out += chunk
        except OSError:
            pass
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        self.assertEqual(os.waitstatus_to_exitcode(status), 0, out)
        self.assertIn(b"got=z91", out)

    def test_no_terminal_raises_oserror(self):
        import subprocess
        code = ("import sys, os; sys.path.insert(0, %r); os.setsid()\n"
                "from factory.core.gates import open_tty\n"
                "try:\n    open_tty()\nexcept OSError:\n    print('refused')\n") % str(ROOT)
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertIn("refused", r.stdout)


if __name__ == "__main__":
    unittest.main()
