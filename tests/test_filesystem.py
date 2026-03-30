"""Tests for SandboxFileSystem – confined read/write/list operations."""
import pytest

from core.models import SandboxConfig
from core.policy import PolicyError
from fs.filesystem import SandboxFileSystem


@pytest.fixture
def fs(tmp_path):
    config = SandboxConfig(workspace_root=tmp_path)
    return SandboxFileSystem(config)


# ---------------------------------------------------------------------------
# write_file / read_file round-trip
# ---------------------------------------------------------------------------

def test_write_and_read_file(fs, tmp_path):
    result = fs.write_file("hello.txt", "world")
    assert result["bytes_written"] == 5

    read = fs.read_file("hello.txt")
    assert read["content"] == "world"


def test_write_creates_parent_dirs(fs):
    fs.write_file("a/b/c.txt", "nested")
    assert fs.read_file("a/b/c.txt")["content"] == "nested"


def test_read_nonexistent_raises(fs):
    with pytest.raises(FileNotFoundError):
        fs.read_file("missing.txt")


def test_read_directory_raises(fs, tmp_path):
    (tmp_path / "subdir").mkdir()
    with pytest.raises(IsADirectoryError):
        fs.read_file("subdir")


# ---------------------------------------------------------------------------
# list_dir
# ---------------------------------------------------------------------------

def test_list_empty_workspace(fs):
    result = fs.list_dir(".")
    assert result["entries"] == []


def test_list_dir_returns_entries(fs):
    fs.write_file("a.txt", "1")
    fs.write_file("b.txt", "2")
    entries = fs.list_dir(".")["entries"]
    names = [e["name"] for e in entries]
    assert sorted(names) == ["a.txt", "b.txt"]


def test_list_dir_entry_fields(fs):
    fs.write_file("x.txt", "hello")
    entries = fs.list_dir(".")["entries"]
    entry = entries[0]
    assert entry["name"] == "x.txt"
    assert entry["is_dir"] is False
    assert entry["size"] == 5


def test_list_nonexistent_dir_raises(fs):
    with pytest.raises(FileNotFoundError):
        fs.list_dir("no_such_dir")


def test_list_file_as_dir_raises(fs):
    fs.write_file("f.txt", "data")
    with pytest.raises(NotADirectoryError):
        fs.list_dir("f.txt")


# ---------------------------------------------------------------------------
# Path traversal prevention
# ---------------------------------------------------------------------------

def test_write_path_traversal_blocked(fs):
    with pytest.raises(PolicyError, match="escapes workspace root"):
        fs.write_file("../outside.txt", "evil")


def test_read_path_traversal_blocked(fs):
    with pytest.raises(PolicyError, match="escapes workspace root"):
        fs.read_file("../../etc/passwd")


def test_list_path_traversal_blocked(fs):
    with pytest.raises(PolicyError, match="escapes workspace root"):
        fs.list_dir("..")
