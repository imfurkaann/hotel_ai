import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the exact text of the reservation summary rule (rule 14)
idx = content.find('REZERVASYON TAR')
print(repr(content[idx-20:idx+500]))
