"""Unit tests for the hardened file helpers (used by the local CV storage backend)."""

import pytest

from src.utils import secure_file_io as fio

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _confined(storage_root):
    fio.set_allowed_root(storage_root)
    yield
    fio.set_allowed_root(None)


def test_text_bytes_json_roundtrip(storage_root):
    fio.write_text(storage_root / "a.txt", "héllo")
    assert fio.read_text(storage_root / "a.txt") == "héllo"
    fio.write_bytes(storage_root / "sub" / "b.bin", b"\x00\x01")
    assert fio.read_bytes(storage_root / "sub" / "b.bin") == b"\x00\x01"
    fio.write_json(storage_root / "c.json", {"k": [1, 2]})
    assert fio.read_json(storage_root / "c.json") == {"k": [1, 2]}
    assert fio.read_json(storage_root / "missing.json", default={}) == {}
    with pytest.raises(FileNotFoundError):
        fio.read_json(storage_root / "missing.json")


def test_csv_and_yaml_roundtrip(storage_root):
    rows = [{"a": "1", "b": "2"}, {"a": "3", "c": "4"}]
    fio.write_csv(storage_root / "rows.csv", rows)
    assert fio.read_csv(storage_root / "rows.csv") == [
        {"a": "1", "b": "2", "c": ""},
        {"a": "3", "b": "", "c": "4"},
    ]
    fio.write_yaml(storage_root / "s.yaml", {"x": 1})
    assert fio.read_yaml(storage_root / "s.yaml") == {"x": 1}
    assert fio.read_yaml(storage_root / "none.yaml", default=None) is None


def test_path_traversal_outside_root_is_rejected(storage_root):
    assert fio.get_allowed_root() == storage_root.resolve()
    with pytest.raises(fio.PathSecurityError):
        fio.read_text(storage_root / ".." / "outside.txt")
    with pytest.raises(fio.PathSecurityError):
        fio.write_text(storage_root.parent / "outside.txt", "x")


def test_read_size_limit(storage_root):
    fio.write_bytes(storage_root / "big.bin", b"x" * 100)
    with pytest.raises(fio.FileTooLargeError):
        fio.read_bytes(storage_root / "big.bin", max_bytes=10)
    assert len(fio.read_bytes(storage_root / "big.bin", max_bytes=None)) == 100


def test_record_helpers(storage_root):
    path = storage_root / "records.json"
    assert fio.read_all(path) == []
    fio.create_record(path, {"id": "u1", "name": "Ada"})
    fio.create_record(path, {"id": "u2", "name": "Alan", "team": "x"})
    assert fio.find_by_id(path, "u1")["name"] == "Ada"
    assert fio.find_by_id(path, "nope") is None
    assert fio.find_by_field(path, "team", "x") == [{"id": "u2", "name": "Alan", "team": "x"}]
    assert fio.update_record(path, "u1", {"name": "Ada L."})["name"] == "Ada L."
    assert fio.delete_record(path, "u2")["id"] == "u2"
    assert [r["id"] for r in fio.read_all(path)] == ["u1"]
    with pytest.raises(ValueError):
        fio.update_record(path, "missing", {})
    with pytest.raises(ValueError):
        fio.delete_record(path, "missing")
    fio.save_all(path, [])
    assert fio.read_all(path) == []


def test_record_helpers_reject_non_list(storage_root):
    path = storage_root / "obj.json"
    fio.write_json(path, {"not": "a list"})
    with pytest.raises(fio.FileStoreError):
        fio.read_all(path)
