import sys
import asyncio
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")
from backend.models.database import AsyncSessionLocal
from sqlalchemy import text

async def main():
    async with AsyncSessionLocal() as session:
        result = await session.execute(text("SELECT * FROM guest_feedbacks WHERE surname ILIKE '%mueller%'"))
        for row in result.fetchall():
            print(dict(row._mapping))

if __name__ == "__main__":
    asyncio.run(main())
