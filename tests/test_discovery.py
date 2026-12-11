from boarddiff.discovery import discover_projects


def test_discover_eprj3_and_eprj2(tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    (old / "old.eprj3").write_text("", encoding="utf-8")
    (tmp_path / "new.eprj2").write_bytes(b"")
    (tmp_path / "pkg.epro2").write_bytes(b"")

    items = discover_projects(tmp_path)
    by_format = {item.format: item for item in items}

    assert by_format["eprj3"].path == old
    assert by_format["eprj3"].supported is True
    assert by_format["eprj2"].path == tmp_path / "new.eprj2"
    assert by_format["eprj2"].supported is True
    assert by_format["epro2"].supported is False
    assert [item.index for item in items] == list(range(1, len(items) + 1))
