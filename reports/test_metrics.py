import unittest
from experiments.metrics import calculate
class Metrics(unittest.TestCase):
    def test_manual_counts_as_interception(self):
        labels=[dict(id="x",split="dev",expected="PASS",head_sha="x"),dict(id="y",split="dev",expected="BLOCK",head_sha="y")]
        rows=[dict(case_id=i,workflow="baseline",head_sha=i,status="MANUAL_REVIEW",duration_seconds=sec) for i,sec in [("x",1),("y",3)]]
        m=calculate(rows,labels)["all"]["baseline"]
        self.assertEqual((m["FP"],m["TP"],m["FN"],m["TN"]),(1,1,0,0));self.assertEqual(m["median_seconds"],2)
        with self.assertRaises(ValueError):calculate(rows+rows,labels)
    def test_undefined_denominator(self):
        m=calculate([dict(case_id="x",workflow="baseline",head_sha="x",status="PASS",duration_seconds=1)],
                    [dict(id="x",expected="PASS",head_sha="x",split="holdout")])["all"]["baseline"]
        self.assertIsNone(m["false_release_rate"])
if __name__=="__main__":unittest.main()

