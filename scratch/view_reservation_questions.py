import json
import sys

# Reconfigure stdout to use UTF-8 to prevent cp1252 encoding errors on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open("scratch_test_questions.json", "r", encoding="utf-8") as f:
    questions = json.load(f)

for q in questions:
    if q["category"] == "reservations":
        print(f"ID {q['id']}")
        print(f"Q: {q['question']}")
        print(f"Expected: {q['expected']}")
        print("-" * 60)
