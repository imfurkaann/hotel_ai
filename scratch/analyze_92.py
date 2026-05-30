import json, sys
sys.stdout.reconfigure(encoding='utf-8')

# Read 92% results
r = json.load(open('test_results_report.json', 'r', encoding='utf-8'))
passed = [x for x in r['results'] if x['status'] == 'PASSED']
failed = [x for x in r['results'] if x['status'] == 'FAILED']
all_results = r['results']

print(f"PASSED: {len(passed)}")
print(f"FAILED: {len(failed)}")
print()
for f in failed:
    qid = f['id']
    cat = f.get('category', '')
    q = f.get('question', '')
    exp = f.get('expected', '')
    act = f.get('actual', '')
    print(f"ID {qid} | {cat} | {q}")
    print(f"  Expected: {exp}")
    print(f"  Got: {act[:150]}")
    print()
