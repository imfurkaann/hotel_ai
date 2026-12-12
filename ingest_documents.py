"""Load the hotel's documents from data/documents into the documents table.

Every .txt, .md, .pdf and .docx file replaces its category (the file name) as one row. The assistant reads the text
(backend/core/knowledge.py); the embedding is stored only because the column is
NOT NULL.

  python ingest_documents.py
"""
import asyncio
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from sqlalchemy import delete

from backend.models.database import AsyncSessionLocal
from backend.models.schema import Document
from backend.services.openai_service import openai_manager

# Files whose category differs from the file name.
CATEGORIES = {
    "checkin_checkout_policy": "checkin_policy",
    "all_inclusive_package": "package_info",
}
# The embedding model rejects inputs over about 8,000 tokens.
_EMBED_CHARS = 8000
_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def category_of(path: Path) -> str:
    name = re.sub(r"\W+", "_", path.stem.casefold()).strip("_")[:50]
    return CATEGORIES.get(name, name)


def read_document(path: Path) -> str:
    """Plain text of a document; "" for other files and for scanned PDFs."""
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8-sig").strip()
    if suffix == ".docx":
        with zipfile.ZipFile(path) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
        # Tabs and line breaks are elements, not text.
        marks = {f"{_WORD}tab": " ", f"{_WORD}br": "\n", f"{_WORD}cr": "\n"}
        lines = ("".join((node.text or "") if node.tag == f"{_WORD}t" else marks.get(node.tag, "")
                         for node in paragraph.iter())
                 for paragraph in root.iter(f"{_WORD}p"))
        return "\n".join(lines).strip()
    if suffix == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages).strip()
    return ""


def load_folder(folder: Path) -> dict:
    """{category: text} for every readable document in the folder."""
    documents: dict = {}
    for path in sorted(folder.iterdir()):
        if path.is_file() and (text := read_document(path)):
            category = category_of(path)
            documents[category] = f"{documents[category]}\n\n{text}" if category in documents else text
    return documents


async def main() -> None:
    folder = Path(__file__).parent / "data" / "documents"
    texts = load_folder(folder)
    if not texts:
        print(f"No readable documents in {folder}")
        return
    embeddings = (await openai_manager.generate_embeddings(
        [content[:_EMBED_CHARS] for content in texts.values()]))["embeddings"]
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
