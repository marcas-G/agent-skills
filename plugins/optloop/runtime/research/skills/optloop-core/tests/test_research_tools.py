import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from research_context import recent_attempts, render_context, pause_requested
from comparison_protocol import capture, compare


class ResearchToolsTests(unittest.TestCase):
    def test_retrieve_existing_attempt_evidence_without_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = root / ".optloop-runtime"
            attempt = runtime / "attempts" / "attempt-0001"
            attempt.mkdir(parents=True)
            (attempt / "summary.json").write_text(json.dumps({"hypothesis": "cache decoded rows"}))
            (attempt / "decision.json").write_text(json.dumps({"decision": "reject", "finding": "stale rows", "failure_category": "correctness"}))
            before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
            rows = recent_attempts(runtime, limit=2, query="cache")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["finding"], "stale rows")
            self.assertIn("correctness", render_context(root))
            self.assertEqual(before, sorted(str(p.relative_to(root)) for p in root.rglob("*")))

    def test_pause_requires_explicit_boolean(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(pause_requested(root))
            state = root / ".optloop-runtime" / "state.json"
            state.parent.mkdir()
            state.write_text('{"stop_requested": "true"}')
            self.assertFalse(pause_requested(root))
            state.write_text('{"stop_requested": true}')
            self.assertTrue(pause_requested(root))

    def test_invalid_attempt_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp)
            attempt = runtime / "attempts" / "broken"
            attempt.mkdir(parents=True)
            (attempt / "summary.json").write_text("{bad")
            self.assertEqual(recent_attempts(runtime), [])

    def test_protocol_drift_and_scope_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "benchmark.json").write_text("old")
            a = capture(root, ["benchmark.json"], "latency-v1")
            b = capture(root, ["benchmark.json"], "latency-v1")
            self.assertTrue(compare(a, b)["compatible_declared_inputs"])
            self.assertFalse(compare(a, capture(root, ["benchmark.json"], "new-scope"))["compatible_declared_inputs"])
            (root / "benchmark.json").write_text("changed")
            result = compare(a, capture(root, ["benchmark.json"], "latency-v1"))
            self.assertEqual(result["changed"], ["benchmark.json"])
            self.assertFalse(result["compatible_declared_inputs"])

    def test_protocol_requires_explicit_files_within_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                capture(root, [], "scope")
            with self.assertRaises(ValueError):
                capture(root, ["../external"], "scope")


if __name__ == "__main__":
    unittest.main()
