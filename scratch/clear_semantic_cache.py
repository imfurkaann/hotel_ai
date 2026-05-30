import asyncio
import sys
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")

from backend.models.database import AsyncSessionLocal
from sqlalchemy import text

async def main():
    async with AsyncSessionLocal() as db:
        await db.execute(text("TRUNCATE TABLE semantic_cache;"))
        await db.commit()
    print("semantic_cache table has been cleared successfully!")

if __name__ == "__main__":
    asyncio.run(main())
