"""Run the scoring engine over benchmark cases and print quality metrics.

    python manage.py calibrate                       built-in SYNTHETIC cases (checks the engine, validates nothing about real-world accuracy)
    python manage.py calibrate --cases reviewed.json human-reviewed cases in the schema described in core/services/calibration.py
    python manage.py calibrate --json out.json       also write the full report
"""
import json
from django.core.management.base import BaseCommand
from core.services import calibration


class Command(BaseCommand):
    help = "Benchmark the scoring engine: MAE, evaluator agreement, ICC, citation accuracy, consistency, missing-evidence handling."

    def add_arguments(self, p):
        p.add_argument("--cases", help="JSON file of human-reviewed cases"); p.add_argument("--json", help="write the full report here")

    def handle(self, *a, **o):
        cases = calibration.load_json(o["cases"]) if o.get("cases") else None
        rep = calibration.run_all(cases)
        self.stdout.write(rep["notice"] + "\n")
        for k in ("cases", "kinds_covered", "mean_absolute_error", "max_absolute_error", "band_agreement_kappa", "evaluator_agreement", "evaluator_mean_abs_diff", "inter_rater_icc", "evidence_citation_accuracy", "score_consistency", "missing_evidence_handling", "critical_status_accuracy", "status_accuracy"):
            self.stdout.write(f"{k:32s} {rep[k]}")
        if o.get("json"):
            with open(o["json"], "w", encoding="utf-8") as f: json.dump(rep, f, indent=2)
