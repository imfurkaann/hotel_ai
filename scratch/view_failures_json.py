import json
import sys

# Reconfigure stdout to use UTF-8 to prevent cp1252 encoding errors on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open("test_results_report.json", "r", encoding="utf-8") as f:
    report = json.load(f)

with open("test_results_report.json", "r", encoding="utf-8") as f:
    report = json.load(f)

for res in report["results"]:
    if res["status"] != "PASSED":
        print(f"ID {res['id']} ({res['category']}) - Status: {res['status']}")
        print(f"Q: {res['question']}")
        print(f"Expected: {res['expected']}")
        print(f"Actual: {res['actual']}")
        print(f"Feedback: {res['feedback']}")
        print("-" * 60)

