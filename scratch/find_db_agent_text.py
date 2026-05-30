import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the relevant section and print it
idx = content.find('guest_feedbacks')
print("=== Found 'guest_feedbacks' at:", idx)
print(content[max(0,idx-200):idx+300])
print("\n\n")
idx2 = content.find('GİRİŞ/ÇIKIŞ')
print("=== Found 'GİRİŞ/ÇIKIŞ' at:", idx2)
if idx2 >= 0:
    print(repr(content[idx2:idx2+500]))
