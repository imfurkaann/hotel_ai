"""
Ingest hotel policy documents into the database.
Run this script to load documents and generate embeddings.
"""
import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from backend.agents.document_agent import DocumentAgent
from backend.services.openai_service import openai_manager
from backend.models.database import init_db
from backend.config import logger


async def ingest_documents():
    """Ingest all policy documents."""
    print("📄 Document Ingestion Started...")
    print("="*60)
    
    # Initialize database
    await init_db()
    
    # Create document agent
    doc_agent = DocumentAgent(openai_manager)
    
    # Define documents to ingest
    documents_path = Path("data/documents")
    documents = [
        {
            "file": "cancellation_policy.txt",
            "category": "cancellation_policy",
            "metadata": {"source": "official", "version": "2026.07", "verified_against": "live_database"}
        },
        {
            "file": "checkin_checkout_policy.txt",
            "category": "checkin_policy",
            "metadata": {"source": "official", "version": "2026.07", "verified_against": "live_database"}
        },
        {
            "file": "all_inclusive_package.txt",
            "category": "package_info",
            "metadata": {"source": "official_document", "version": "2024.12", "operational_hours": "use_live_database"}
        },
    ]
    
    total_chunks = 0
    
    for doc_info in documents:
        file_path = documents_path / doc_info["file"]
        
        if not file_path.exists():
            print(f"⚠️  File not found: {file_path}")
            continue
        
        print(f"\n📖 Processing: {doc_info['file']}")
        print(f"   Category: {doc_info['category']}")
        
        # Read document content
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        print(f"   Content length: {len(content)} characters")
        
        # Ingest document
        try:
            chunks_count = await doc_agent.ingest_document(
                content=content,
                category=doc_info["category"],
                metadata=doc_info["metadata"],
                chunk_size=800,
                chunk_overlap=150
            )
            
            total_chunks += chunks_count
            print(f"   ✅ Created {chunks_count} chunks")
            
        except Exception as e:
            print(f"   ❌ Error: {str(e)}")
            logger.error(f"Failed to ingest {doc_info['file']}: {e}", exc_info=True)
    
    print("\n" + "="*60)
    print(f"✅ Document Ingestion Complete!")
    print(f"📊 Total chunks created: {total_chunks}")
    print(f"💾 Documents stored in database")


if __name__ == "__main__":
    asyncio.run(ingest_documents())
