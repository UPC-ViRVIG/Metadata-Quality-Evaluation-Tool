"""
datasource/upload_store.py
--------------------------
Intake for RDF files uploaded through the dashboard.

Nothing is written to disk. An upload is parsed straight into a graph,
which is kept in the graph cache under a new random upload id; an
upload source (datasource/sources/uploaded_file.py) finds it there by
that id. The graph in the cache is therefore the only copy: once it is
evicted to free memory, or the backend restarts, the source reports
that the file has to be uploaded again.

Every upload gets a new id, so uploading a changed file never serves
the previous contents from the cache.
"""

import logging
import re
import uuid
from pathlib import PureWindowsPath

from rdflib import Graph
from rdflib.util import guess_format

import echoes_mqe.graph.graph_cache as _cache
from echoes_mqe.graph.interning_store import InterningMemory

MAX_UPLOAD_BYTES = 200 * 1024 * 1024

_UNSAFE_CHARS = re.compile(r"[^\w\-.]")


class UploadError(ValueError):
    """
    Raised when an uploaded file cannot be accepted.

    The message is written to be shown to the user directly, because
    every case is something they can act on: an empty file, one that is
    too large, one that is not readable RDF, or a name with nothing
    usable in it.
    """


def source_config(upload_id: str) -> dict:
    """
    Return the source configuration of an upload.

    This is also the graph cache key, so the upload endpoint and the
    upload source must both build it here.

    Parameters
    ----------
    upload_id : str
        Identifier returned when the file was uploaded.

    Returns
    -------
    dict
        Structure: {"type": "upload", "upload_id": str}
    """
    return {"type": "upload", "upload_id": upload_id}


def save(filename: str, content: bytes) -> dict:
    """
    Parse an uploaded RDF file into memory and describe how to use it.

    Parameters
    ----------
    filename : str
        Name reported by the browser. Only its final component is used,
        and unsafe characters are replaced; it serves to guess the
        serialisation and to name the source.
    content : bytes
        Raw file contents.

    Returns
    -------
    dict
        Structure:

            {
                "upload_id":    str,
                "filename":     str,
                "format":       str,
                "size_bytes":   int,
                "triple_count": int
            }

        upload_id is what belongs in an upload source configuration.

    Raises
    ------
    UploadError
        If the file is empty, exceeds the size limit, has no usable
        name or no recognised extension, cannot be parsed, or has more
        triples than the graph cache may hold for uploads.
    """
    if not content:
        raise UploadError("The uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        limit_mb = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise UploadError(
            f"The uploaded file is larger than the {limit_mb} MB limit."
        )

    safe_name = _safe_name(filename)
    rdf_format = guess_format(safe_name)
    if not rdf_format:
        raise UploadError(
            "Could not tell the RDF format from the file name. Use one of "
            ".ttl, .rdf, .owl, .xml, .nt, .n3 or .jsonld."
        )

    graph = Graph(store=InterningMemory())
    rdflib_logger = logging.getLogger("rdflib")
    previous_level = rdflib_logger.level
    rdflib_logger.setLevel(logging.CRITICAL)
    try:
        graph.parse(data=content, format=rdf_format)
    except Exception as exc:
        raise UploadError(
            f"The file could not be read as {rdf_format}: {str(exc)[:200]}"
        ) from exc
    finally:
        rdflib_logger.setLevel(previous_level)

    triple_count = len(graph)
    upload_budget = _cache.budget(upload=True)
    if triple_count > upload_budget:
        raise UploadError(
            f"The file has {triple_count:,} triples, more than this server "
            f"can hold ({upload_budget:,})."
        )

    upload_id = uuid.uuid4().hex
    _cache.store(source_config(upload_id), graph, upload=True)

    return {
        "upload_id":    upload_id,
        "filename":     safe_name,
        "format":       rdf_format,
        "size_bytes":   len(content),
        "triple_count": triple_count,
    }


def _safe_name(filename: str) -> str:
    """
    Reduce a client-supplied filename to a safe single component.

    Parameters
    ----------
    filename : str
        Name as reported by the browser.

    Returns
    -------
    str
        The final path component with unsafe characters replaced.

    Raises
    ------
    UploadError
        If nothing usable remains.
    """
    # Windows rules split on both / and \, whatever system the server runs on.
    base = PureWindowsPath(str(filename or "")).name
    safe = _UNSAFE_CHARS.sub("_", base).strip("._")
    if not safe:
        raise UploadError("The uploaded file has no usable name.")
    return safe
