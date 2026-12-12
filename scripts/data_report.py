"""Print what the hotel should fix in its source data.

  python -m scripts.data_report
"""
import asyncio

from backend.core.knowledge import KnowledgeBase, data_issues
from backend.models.database import AsyncSessionLocal
from backend.utils.temporal_context import hotel_now


async def main() -> None:
    data = await KnowledgeBase(AsyncSessionLocal)._load()
    issues = data_issues(data, hotel_now().date().isoformat())
    print("\n".join(issues) or "No data issues.")


if __name__ == "__main__":
    asyncio.run(main())
