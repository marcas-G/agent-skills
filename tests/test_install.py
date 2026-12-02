import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install.py"


class InstallerTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                              cwd=ROOT, text=True, capture_output=True)

    def test_install_universal_and_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            r = self.run_cli("--agent", "universal", "--scope", "project",
                             "--target", temp, "--only", "explain-clearly", "optloop")
            self.assertEqual(r.returncode, 0, r.stderr)
            dst = Path(temp) / ".agents" / "skills"
            self.assertTrue((dst / "explain-clearly" / "SKILL.md").is_file())
            self.assertTrue((dst / "optloop" / "_plugin" / "scripts" / "optloop.py").is_file())
            self.assertFalse((dst / "explain-clearly" / "_plugin").exists())
            self.assertTrue((dst / "explain-clearly" / "references" / "examples.md").is_file())
            duplicate = self.run_cli("--agent", "universal", "--scope", "project",
                                     "--target", temp, "--only", "explain-clearly")
            self.assertNotEqual(duplicate.returncode, 0)
            replace = self.run_cli("--agent", "universal", "--scope", "project",
                                   "--target", temp, "--only", "explain-clearly", "--force")
            self.assertEqual(replace.returncode, 0, replace.stderr)

    def test_list_matches_supported_skills(self):
        r = self.run_cli("--list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(set(r.stdout.splitlines()), {
            "explain-clearly", "cross-domain-research", "clarify-requirements", "recursive-system-design", "optloop",
        })
        self.assertEqual(len(r.stdout.splitlines()), 5)

    def test_preflight_prevents_partial_install(self):
        with tempfile.TemporaryDirectory() as temp:
            dst = Path(temp) / ".agents" / "skills" / "optloop"
            dst.mkdir(parents=True)
            sentinel = dst / "keep.txt"
            sentinel.write_text("keep", encoding="utf-8")
            r = self.run_cli("--target", temp, "--only", "explain-clearly", "optloop")
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse((dst.parent / "explain-clearly").exists())
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

    def test_no_runtime_and_duplicate_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            r = self.run_cli("--target", temp, "--only", "optloop", "optloop",
                             "--no-runtime")
            self.assertEqual(r.returncode, 0, r.stderr)
            dst = Path(temp) / ".agents" / "skills" / "optloop"
            self.assertTrue((dst / "SKILL.md").is_file())
            self.assertFalse((dst / "_plugin").exists())

    def test_force_refuses_file_target(self):
        with tempfile.TemporaryDirectory() as temp:
            dst = Path(temp) / ".agents" / "skills" / "explain-clearly"
            dst.parent.mkdir(parents=True)
            dst.write_text("keep", encoding="utf-8")
            r = self.run_cli("--target", temp, "--only", "explain-clearly", "--force")
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(dst.read_text(encoding="utf-8"), "keep")

    def test_dry_run_never_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            r = self.run_cli("--agent", "gemini", "--scope", "user",
                             "--target", temp, "--only", "optloop", "--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse((Path(temp) / ".gemini").exists())

    def test_portable_locations(self):
        paths = {
            "cursor": ".cursor/skills",
            "opencode": ".opencode/skills",
            "gemini": ".gemini/skills",
            "copilot": ".github/skills",
            "claude": ".claude/skills",
            "codex": ".agents/skills",
        }
        for agent, relative in paths.items():
            with self.subTest(agent=agent), tempfile.TemporaryDirectory() as temp:
                r = self.run_cli("--agent", agent, "--scope", "project",
                                 "--target", temp, "--only", "explain-clearly", "--no-runtime")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertTrue((Path(temp) / relative / "explain-clearly" / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
