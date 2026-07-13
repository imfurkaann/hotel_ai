import pytest

from backend.agents.document_agent import DocumentAgent


class NoNetworkManager:
    async def generate_embeddings(self, texts):
        raise AssertionError("local verified documents must not call embeddings")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "category"),
    [
        ("Check-in saatleri nedir?", "checkin_policy"),
        ("What time is check-out?", "checkin_policy"),
        ("Wie kann ich stornieren?", "cancellation_policy"),
        ("Quelles boissons premium sont incluses ?", "package_info"),
        ("هل المشروبات المستوردة مشمولة؟", "package_info"),
        ("Что включено в пакет?", "package_info"),
    ],
)
async def test_verified_local_documents_skip_embedding(question, category):
    result = await DocumentAgent(NoNetworkManager()).execute(question)

    assert result["documents_found"] == 1
    assert result["documents"][0]["category"] == category
    assert result["tokens_used"] == 0
    assert result["cost"] == 0.0
    assert "hotelexample.com" not in result["documents"][0]["content"]


def test_package_excerpt_is_focused_on_premium_drinks():
    docs = DocumentAgent(NoNetworkManager())._local_search(
        "Are premium imported drinks included?"
    )

    assert docs
    assert "Dahil OLMAYAN" in docs[0]["content"]
    assert "premium" in docs[0]["content"].casefold()