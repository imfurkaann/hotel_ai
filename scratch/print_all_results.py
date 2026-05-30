import json, sys
sys.stdout.reconfigure(encoding='utf-8')

r = json.load(open('test_results_report.json', 'r', encoding='utf-8'))
all_results = r['results']

# Reconstruct "40% era" failing test IDs based on conversation history
# From the transcript, the 40% run had these failures. We need to identify which currently pass
# that would have failed before. We know:
# - Initial: ~40 passed (40%)
# - After first optimization wave: ~78 passed (78%)  
# - Current: 92 passed (92%)

# Print all 100 questions with pass/fail
for item in sorted(all_results, key=lambda x: x['id']):
    status = item['status']
    q = item.get('question', '')
    cat = item.get('category', '')
    exp = item.get('expected', '')
    act = item.get('actual', '')
    print(f"{'✅' if status=='PASSED' else '❌'} ID {item['id']:3d} [{cat:20s}] {q[:80]}")
    if status == 'FAILED':
        print(f"    Beklenen: {exp[:100]}")
        print(f"    Gelen   : {act[:100]}")
