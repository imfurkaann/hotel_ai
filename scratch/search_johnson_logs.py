import sys

# Reconfigure stdout to use UTF-8 to prevent cp1252 encoding errors on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open("logs/hotel_ai.log", "r", encoding="utf-8") as f:
    for line in f:
        if "johnson" in line.lower() or "204" in line:
            print(line.strip())
