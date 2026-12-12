"""Every document in the folder is loaded, whatever its format."""

import asyncio
import zipfile

import ingest_documents
from ingest_documents import category_of, load_folder, read_document

_DOCX = (
    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    "<w:p><w:r><w:t>Pets are </w:t></w:r><w:r><w:t>not allowed</w:t></w:r></w:p>"
    "<w:p><w:r><w:t>Quiet after 23:00</w:t></w:r></w:p></w:body></w:document>"
)


def test_folder_files_become_categories(tmp_path):
    (tmp_path / "Pet Rules.md").write_text("# Pets\nNo pets.", encoding="utf-8")
    with zipfile.ZipFile(tmp_path / "house.docx", "w") as archive:
        archive.writestr("word/document.xml", _DOCX)
    (tmp_path / "photo.png").write_bytes(b"x")
    (tmp_path / "empty.txt").write_text("  ", encoding="utf-8")

    assert load_folder(tmp_path) == {
        "house": "Pets are not allowed\nQuiet after 23:00",
        "pet_rules": "# Pets\nNo pets.",
    }


def test_the_original_three_keep_their_categories(tmp_path):
    assert category_of(tmp_path / "checkin_checkout_policy.txt") == "checkin_policy"
    assert category_of(tmp_path / "all_inclusive_package.txt") == "package_info"


def test_word_tabs_and_line_breaks_keep_words_apart(tmp_path):
    body = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Check-in</w:t><w:tab/><w:t>14:00</w:t><w:br/>"
            "<w:t>Check-out 12:00</w:t></w:r></w:p></w:body></w:document>")
    with zipfile.ZipFile(tmp_path / "times.docx", "w") as archive:
        archive.writestr("word/document.xml", body)

    assert read_document(tmp_path / "times.docx") == "Check-in 14:00\nCheck-out 12:00"


def test_a_long_document_is_stored_whole_but_embedded_in_part(tmp_path, monkeypatch):
    folder = tmp_path / "data" / "documents"
    folder.mkdir(parents=True)
    (folder / "manual.txt").write_text("x" * 50_000, encoding="utf-8")
    sent, stored = [], []

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *error):
            return False

        async def execute(self, statement):
            pass

        def add(self, row):
            stored.append(row)

        async def commit(self):
            pass

    async def embeddings(texts):
        sent.extend(texts)
        return {"embeddings": [[0.0] for _ in texts]}

    monkeypatch.setattr(ingest_documents, "__file__", str(tmp_path / "ingest_documents.py"))
    monkeypatch.setattr(ingest_documents, "AsyncSessionLocal", Session)
    monkeypatch.setattr(ingest_documents.openai_manager, "generate_embeddings", embeddings)

    asyncio.run(ingest_documents.main())

    assert len(sent[0]) <= 8000
    assert len(stored[0].content) == 50_000
