import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "metric_gate.py"


class MetricGateTests(unittest.TestCase):
    def run_gate(self, baseline, candidate, direction="lower", min_rel=0.03, extra=()):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            baseline_path = td / "baseline.json"
            candidate_path = td / "candidate.json"
            baseline_path.write_text(json.dumps({"samples": baseline}), encoding="utf-8")
            candidate_path.write_text(json.dumps({"samples": candidate}), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable, str(SCRIPT),
                    "--baseline", str(baseline_path),
                    "--candidate", str(candidate_path),
                    "--direction", direction,
                    "--iterations", "2000",
                    *(extra or ("--min-relative-improvement", str(min_rel))),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            return proc.returncode, json.loads(proc.stdout)

    def test_accepts_clear_improvement(self):
        code, result = self.run_gate([100, 102, 99, 101, 100, 103], [90, 89, 91, 88, 90, 89])
        self.assertEqual(code, 0)
        self.assertEqual(result["decision"], "ACCEPT")

    def test_rejects_clear_regression(self):
        code, result = self.run_gate([100, 99, 101, 100, 98, 102], [110, 111, 109, 112, 108, 111])
        self.assertEqual(code, 1)
        self.assertEqual(result["decision"], "REJECT")

    def test_uncertain_overlapping_distributions_do_not_pass(self):
        # Sorted marginal draws falsely imply a constant 10-unit difference.
        code, result = self.run_gate([10, 110, 10, 110], [0, 100, 0, 100])
        self.assertNotEqual(code, 0)
        self.assertEqual(result["decision"], "RERUN")
        self.assertLess(result["absolute_favorable_difference_ci"][0], 0)

    def test_nonpositive_baseline_does_not_pass_relative_gate(self):
        code, result = self.run_gate([-1, 0, 1], [-3, -3, -3])
        self.assertEqual(code, 1)
        self.assertEqual(result["decision"], "RERUN")

    def test_nonfinite_samples_are_invalid(self):
        code, result = self.run_gate([100, 101], [float("nan"), 90])
        self.assertEqual(code, 2)
        self.assertEqual(result["decision"], "INVALID")

    def test_positive_but_subthreshold_improvement_is_rejected(self):
        code, result = self.run_gate([100, 100], [99, 99])
        self.assertEqual(code, 1)
        self.assertEqual(result["decision"], "REJECT")

    def test_paired_bootstrap_preserves_matching(self):
        baseline = [10, 110, 10, 110]
        candidate = [0, 100, 0, 100]
        code, result = self.run_gate(baseline, candidate, extra=("--paired",))
        self.assertEqual(code, 0)
        self.assertEqual(result["bootstrap_design"], "paired")
        for endpoint in result["absolute_favorable_difference_ci"]:
            self.assertAlmostEqual(endpoint, 10)

    def test_paired_requires_equal_lengths(self):
        code, result = self.run_gate([10, 20, 30], [1, 2], extra=("--paired",))
        self.assertEqual(code, 2)
        self.assertEqual(result["decision"], "INVALID")

    def test_absolute_metric_with_negative_values(self):
        code, result = self.run_gate([-3, -3, -3], [-1, -1, -1], direction="higher",
                                     extra=("--min-absolute-improvement", "1.5"))
        self.assertEqual(code, 0)
        self.assertEqual(result["improvement_scale"], "absolute")
        self.assertEqual(result["absolute_favorable_difference_ci"], [2, 2])
        self.assertIsNone(result["relative_improvement_ci"])

    def test_absolute_metric_subthreshold(self):
        code, result = self.run_gate([0, 0, 0], [1, 1, 1], direction="higher",
                                     extra=("--min-absolute-improvement", "2"))
        self.assertEqual(code, 1)
        self.assertEqual(result["decision"], "REJECT")

    def test_reruns_on_too_few_samples(self):
        code, result = self.run_gate([100], [99])
        self.assertEqual(code, 1)
        self.assertEqual(result["decision"], "RERUN")


if __name__ == "__main__":
    unittest.main()
