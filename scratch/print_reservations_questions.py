import json
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open("scratch_test_questions.json", "r", encoding="utf-8") as f:
    questions = json.load(f)

for q in questions:
    if q["category"] == "reservations":
        print(f"ID {q['id']} | Q: {q['question']}")
        print(f"Expected: {q['expected']}")
        print("-" * 50)
