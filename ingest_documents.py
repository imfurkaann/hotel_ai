"""Load the hotel's policy documents from data/documents into the documents table.

Each file replaces its category as one row. The assistant reads the text
(backend/core/knowledge.py); the embedding is stored only because the column is
NOT NULL.

  python ingest_documents.py
"""
import asyncio
import json
from pathlib import Path

from sqlalchemy import delete

from backend.models.database import AsyncSessionLocal
from backend.models.schema import Document
from backend.services.openai_service import openai_manager

DOCUMENTS = {
    "cancellation_policy.txt": "cancellation_policy",
    "checkin_checkout_policy.txt": "checkin_policy",
    "all_inclusive_package.txt": "package_info",
}


async def main() -> None:
    folder = Path(__file__).parent / "data" / "documents"
    texts = {category: (folder / name).read_text(encoding="utf-8")
             for name, category in DOCUMENTS.items()}
    embeddings = (await openai_manager.generate_embeddings(list(texts.values())))["embeddings"]
    async with AsyncSessionLocal() as db:
        for (category, content), embedding in zip(texts.items(), embeddings):
            await db.execute(delete(Document).where(Document.category == category))
            db.add(Document(content=content, embedding=json.dumps(embedding),
                            category=category, meta_data={"source": "data/documents"}))
        await db.commit()
    for category, content in texts.items():
        print(f"{category}: {len(content)} characters")


if __name__ == "__main__":
    asyncio.run(main())
