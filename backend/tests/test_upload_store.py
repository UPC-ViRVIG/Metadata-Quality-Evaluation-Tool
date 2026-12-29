"""
tests/test_upload_store.py
--------------------------
Unit tests for the uploaded file intake and the upload source.

Covers the contract the upload endpoint depends on: an upload is parsed
into memory and nothing is written to disk, the upload source finds the
graph by its id, a re-upload gets a new id, the serialisation is guessed
from the extension, a client-supplied name is reduced to a safe single
component, and the cases that must be refused. Also covers what a user
sees once the graph has left memory: a request to upload again.
"""

import pytest

import echoes_mqe.graph.graph_cache as graph_cache
import echoes_mqe.datasource.upload_store as upload_store
from echoes_mqe.datasource.datasource_factory import DataSourceFactory
from echoes_mqe.datasource.datasource_exceptions import DataSourceLoadError
from echoes_mqe.datasource.upload_store import (
    MAX_UPLOAD_BYTES,
    UploadError,
    save,
    source_config,
)


TURTLE = b'<http://example.org/a> <http://purl.org/dc/elements/1.1/title> "A" .\n'


@pytest.fixture(autouse=True)
def empty_cache():
    """Run every test against an empty graph cache."""
    graph_cache.clear()
    yield
    graph_cache.clear()


def _load(result: dict):
    """Load an upload the way an evaluation does."""
    return DataSourceFactory.create({
        "type":      "upload",
        "upload_id": result["upload_id"],
        "filename":  result["filename"],
    }).load()


# ------------------------------------------------------------------
# SUCCESS CASES
# ------------------------------------------------------------------

def test_upload_is_loaded_by_its_id():
    """The id handed back must load as the parsed graph."""

    result = save("dataset.ttl", TURTLE)

    assert len(_load(result)) == 1
    assert result["triple_count"] == 1
    assert result["size_bytes"] == len(TURTLE)
    assert result["filename"] == "dataset.ttl"


def test_nothing_is_written_to_disk(tmp_path, monkeypatch):
    """An upload leaves no file behind, wherever the process runs."""

    monkeypatch.chdir(tmp_path)
    save("dataset.ttl", TURTLE)

    assert not hasattr(upload_store, "UPLOAD_DIR")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("name,expected", [
    ("dataset.ttl",    "turtle"),
    ("dataset.nt",     "nt"),
    ("dataset.n3",     "n3"),
])
def test_format_is_guessed_from_the_extension(name, expected):
    """The format comes from the name, and the file is parsed as it."""

    assert save(name, TURTLE)["format"] == expected


def test_same_file_twice_gets_a_new_id():
    """
    Re-uploading must get a new id.

    The graph cache is keyed by source configuration, so reusing an id
    would serve the previous contents.
    """
    first = save("dataset.ttl", TURTLE)
    second = save("dataset.ttl", TURTLE)

    assert first["upload_id"] != second["upload_id"]


# ------------------------------------------------------------------
# NAME HANDLING
# ------------------------------------------------------------------

@pytest.mark.parametrize("name", [
    "../../evil.ttl",
    "..\\..\\evil.ttl",
    "/etc/passwd.ttl",
    "C:\\Windows\\evil.ttl",
])
def test_client_name_is_reduced_to_its_final_component(name):
    """Only the final path component of a supplied name is kept."""

    result = save(name, TURTLE)

    assert result["filename"] == "evil.ttl" or result["filename"] == "passwd.ttl"
    assert ".." not in result["filename"]


def test_unsafe_characters_are_replaced():
    """Spaces and punctuation are reduced to a safe single component."""

    result = save("my data (final).ttl", TURTLE)

    assert result["filename"] == "my_data__final_.ttl"
    assert result["format"] == "turtle"


# ------------------------------------------------------------------
# ERROR CASES
# ------------------------------------------------------------------

def test_empty_file_is_rejected():
    """An empty upload is a mistake worth reporting, not an empty graph."""

    with pytest.raises(UploadError, match="empty"):
        save("dataset.ttl", b"")


def test_oversized_file_is_rejected():
    """The size limit is enforced before anything is parsed."""

    with pytest.raises(UploadError, match="larger than"):
        save("dataset.ttl", b"x" * (MAX_UPLOAD_BYTES + 1))


@pytest.mark.parametrize("name", ["", "...", "___", None])
def test_unusable_name_is_rejected(name):
    """A name with nothing safe left in it is refused."""

    with pytest.raises(UploadError, match="usable name"):
        save(name, TURTLE)


def test_unknown_extension_is_rejected():
    """Without a format there is nothing to parse the file as."""

    with pytest.raises(UploadError, match="format"):
        save("dataset.bin", TURTLE)


def test_unparseable_file_is_rejected_on_upload():
    """A file that is not RDF is refused at once, not at the first run."""

    with pytest.raises(UploadError, match="could not be read as turtle"):
        save("dataset.ttl", b"this is not turtle <<<")


def test_file_over_the_cache_limit_is_rejected(monkeypatch):
    """A graph the upload budget could not keep would be lost at once."""

    monkeypatch.setattr(graph_cache, "MAX_UPLOAD_TRIPLES", 0)

    with pytest.raises(UploadError, match="more than this server can hold"):
        save("dataset.ttl", TURTLE)


# ------------------------------------------------------------------
# AFTER THE GRAPH HAS LEFT MEMORY
# ------------------------------------------------------------------

def test_evicted_upload_asks_to_be_uploaded_again():
    """Once evicted or lost to a restart, loading names the file."""

    result = save("dataset.ttl", TURTLE)
    graph_cache.invalidate(source_config(result["upload_id"]))

    with pytest.raises(DataSourceLoadError, match="'dataset.ttl'.*upload the file again"):
        _load(result)
