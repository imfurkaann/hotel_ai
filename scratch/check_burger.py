import asyncio
import sys
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")

from backend.models.database import AsyncSessionLocal
from sqlalchemy import text

async def f():
    async with AsyncSessionLocal() as db:
        r1 = await db.execute(text("SELECT * FROM menu_items WHERE name ILIKE '%burger%'"))
        print("menu_items:", [dict(r) for r in r1.mappings().all()])
        r2 = await db.execute(text("SELECT * FROM room_service_items WHERE name ILIKE '%burger%'"))
        print("room_service_items:", [dict(r) for r in r2.mappings().all()])

if __name__ == "__main__":
    asyncio.run(f())
