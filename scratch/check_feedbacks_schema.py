import sys
import asyncio
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")
from backend.models.database import AsyncSessionLocal
from sqlalchemy import text

# Reconfigure stdout to use UTF-8 to prevent cp1252 encoding errors on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(text("SELECT * FROM guest_feedbacks LIMIT 1"))
        for row in result.fetchall():
            print(dict(row._mapping))

if __name__ == "__main__":
    asyncio.run(main())
