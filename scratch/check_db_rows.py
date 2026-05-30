import asyncio
import sys
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")

from backend.models.database import AsyncSessionLocal
from sqlalchemy import text

async def f():
    async with AsyncSessionLocal() as db:
        res = await db.execute(text("SELECT * FROM reservations WHERE room_number = '204' OR LOWER(surname) = 'johnson'"))
        for row in res.mappings().all():
            print(dict(row))

if __name__ == "__main__":
    asyncio.run(f())
