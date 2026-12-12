"""Every document in the folder is loaded, whatever its format."""

import zipfile

from ingest_documents import category_of, load_folder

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
