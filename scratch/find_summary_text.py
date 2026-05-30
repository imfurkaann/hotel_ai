import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find and print the summary prompt section
idx = content.find('14. REZERVASYON')
if idx < 0:
    idx = content.find('REZERVASYON TAR')
    print("Looking for REZERVASYON TAR:", idx)
    if idx >= 0:
        print(repr(content[idx:idx+400]))
else:
    print("Found 14. REZERVASYON at:", idx)
    print(repr(content[idx:idx+400]))

# Also check if Fix4 needs to be applied
idx2 = content.find('REZERVASYON TAR\u0130HLER\u0130')
print("\n\nRezervasyon Tarihleri at:", idx2)
if idx2 >= 0:
    print(repr(content[idx2:idx2+400]))
