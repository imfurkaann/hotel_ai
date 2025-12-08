"""
Re-ingest updated check-in/checkout document.
"""
import asyncio
import sqlite3
from backend.agents.document_agent import DocumentAgent
from backend.services.openai_service import OpenAIManager

async def reingest_checkin():
    # Check current categories
    conn = sqlite3.connect('hotel_ai.db')
    cursor = conn.cursor()
    cursor.execute('SELECT DISTINCT category, COUNT(*) FROM documents GROUP BY category')
    print("Current documents:")
    for cat, count in cursor.fetchall():
        print(f"  {cat}: {count} chunks")
    
    # Delete old checkin_policy
    cursor.execute("DELETE FROM documents WHERE category = 'checkin_policy'")
    conn.commit()
    deleted = cursor.rowcount
    print(f"\n✓ Deleted {deleted} old checkin_policy chunks")
    conn.close()
    
    # Re-ingest updated document
    print("\n📖 Re-ingesting updated checkin_checkout_policy.txt...")
    
    openai_manager = OpenAIManager()
    doc_agent = DocumentAgent(openai_manager)
    
    with open('data/documents/checkin_checkout_policy.txt', 'r', encoding='utf-8') as f:
        content = f.read()
    
    chunks_count = await doc_agent.ingest_document(
        content=content,
        category="checkin_policy",
        metadata={"source": "official", "version": "2024.12"},
        chunk_size=1000,
        chunk_overlap=200
    )
    
    print(f"✓ Created {chunks_count} new chunks")
    
    # Verify
    conn = sqlite3.connect('hotel_ai.db')
    cursor = conn.cursor()
    cursor.execute('SELECT DISTINCT category, COUNT(*) FROM documents GROUP BY category')
    print("\nUpdated documents:")
    for cat, count in cursor.fetchall():
        print(f"  {cat}: {count} chunks")
    conn.close()
    
    print("\n✅ Re-ingestion complete!")

if __name__ == "__main__":
    asyncio.run(reingest_checkin())
