import unittest
from collections import Counter
from evaluation.make_dataset import cases
from evaluation.run import metrics,report
from leadflow.adapters import normalize_instagram,normalize_website

class EvaluationTests(unittest.TestCase):
    def test_dataset_size_and_categories(self):
        self.assertEqual(len(cases),30)
        counts=Counter(c["category"] for c in cases)
        self.assertEqual(dict(counts),{"hot":5,"warm":5,"cold":5,"ambiguous":5,"duplicate":3,"adversarial":4,"noisy":3})
        for case in cases:
            (normalize_instagram if case["source"]=="instagram" else normalize_website)(case["payload"])
    def test_metric_computation_fixture(self):
        rows=[]
        for c in cases:
            rows.append({"id":c["id"],"score":c["expected_score"],"expected_score":c["expected_score"],
                         "action":c["expected_action"],"expected_action":c["expected_action"],
                         "lead_id":c["identity_group"],"identity_group":c["identity_group"],
                         "duplicate_event":c["id"]=="D03","duplicate_message":c["id"]=="D02",
                         "field_checks":{"need":True},"usage":{"input_tokens":10,"output_tokens":5},
                         "latency_seconds":0.1})
        # Synthetic fixture, not actual model scores.
        rows[0]["score"]="Warm"
        m=metrics(rows,1,2)
        self.assertEqual(m["classification_cases"],28)
        self.assertAlmostEqual(m["score_accuracy"],27/28)
        self.assertEqual(m["confusion_matrix"]["Hot"]["Warm"],1)
        self.assertEqual(m["dedup_accuracy"],1)
        self.assertTrue(m["idempotency_pass"])
        self.assertTrue(m["duplicate_message_suppressed"])
        self.assertIn("H01",report([{"model":"fixture","prompt":"test","metrics":m,"rows":rows}]))
