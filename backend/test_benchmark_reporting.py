import json
import tempfile
import unittest
from pathlib import Path

from benchmark_reporting import load_benchmarks


class BenchmarkReportingTests(unittest.TestCase):
    def test_measured_splits_produce_macro_and_pooled_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "model.json"
            artifact.write_text(json.dumps({
                "encoder": "test-encoder", "scope": "Java held-out evaluation", "elapsed_seconds": 12.5,
                "validated_language_pairs": ["java:java"], "limitations": "held-out only",
                "validation": {"tp": 8, "fp": 2, "fn": 2, "tn": 8, "examples": 20,
                               "precision": .8, "recall": .8, "f1": .8},
                "test": {"tp": 6, "fp": 0, "fn": 4, "tn": 10, "examples": 20,
                         "precision": 1., "recall": .6, "f1": .75},
            }), encoding="utf-8")
            result = load_benchmarks(artifact)
        self.assertEqual(result["summary"]["evaluation_count"], 2)
        self.assertAlmostEqual(result["summary"]["macro"]["f1"], .775)
        self.assertEqual(result["summary"]["pooled"]["tp"], 14)
        self.assertAlmostEqual(result["summary"]["pooled"]["precision"], .875)

    def test_invalid_or_missing_artifact_has_no_invented_metrics(self):
        result = load_benchmarks(Path("does-not-exist.json"))
        self.assertEqual(result["runs"], [])
        self.assertIsNone(result["summary"]["macro"])

    def test_live_db_evaluation_runs_and_telemetry_update_benchmarks(self):
        import os
        os.environ["DATABASE_URL"] = "sqlite://"
        import uuid
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool
        import models

        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine)
        uid = uuid.uuid4()
        with sessions() as db:
            db.add(models.User(id=uid, email="b@example.com", name="Bench", hashed_password="x"))
            db.add(models.Job(id=uuid.uuid4(), user_id=uid, status=models.JobStatus.DONE,
                              total_fragments=12, total_pairs=4, runtime_seconds=1.8))
            db.add(models.EvaluationRun(
                id=uuid.uuid4(),
                user_id=uid,
                name="live-test-run",
                encoder="microsoft/graphcodebert-base",
                training_mode="trained_classifier_live",
                language_pairs=["python:python"],
                eligible_for_serving=True,
                scope="Live held-out test",
                experiment_seconds=2.4,
                evaluations=[
                    {"split": "validation", "tp": 9, "fp": 1, "fn": 1, "tn": 9, "examples": 20,
                     "precision": 0.9, "recall": 0.9, "f1": 0.9},
                    {"split": "test", "tp": 8, "fp": 1, "fn": 2, "tn": 9, "examples": 20,
                     "precision": 0.8889, "recall": 0.8, "f1": 0.8421},
                ],
            ))
            db.commit()
            report = load_benchmarks(db=db, user_id=uid)
        engine.dispose()
        self.assertTrue(any(r["artifact"] == "live-test-run" and r["source"] == "live_evaluation" for r in report["runs"]))
        self.assertEqual(report["live_telemetry"]["completed_analyses"], 1)
        self.assertAlmostEqual(report["live_telemetry"]["avg_runtime_seconds"], 1.8)
        self.assertIn("python", report["summary"]["by_language"])


if __name__ == "__main__":
    unittest.main()
