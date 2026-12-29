"""
datasource/sources/uploaded_file.py
-----------------------------------
DataSource strategy for RDF files uploaded through the dashboard.

An upload is parsed into memory when it arrives (datasource/
upload_store.py) and never written to disk, so this strategy has
nothing to read: it returns the graph the graph cache holds for the
upload id. When the cache no longer holds it, because it was evicted to
free memory or the backend restarted, loading fails with a message
asking for the file to be uploaded again.
"""

from rdflib import Graph

from echoes_mqe.datasource.datasource_interface import DataSource
from echoes_mqe.datasource.datasource_exceptions import (
    InvalidDataSourceConfiguration,
    DataSourceLoadError,
)
from echoes_mqe.datasource.upload_store import source_config
import echoes_mqe.graph.graph_cache as _cache


class UploadedFileSource(DataSource):
    """
    DataSource strategy that returns an uploaded file's graph.
    """

    def __init__(self, upload_id: str, filename: str = None):
        """
        Parameters
        ----------
        upload_id : str
            Identifier returned by the upload endpoint.
        filename : str | None
            Name of the uploaded file, used only in messages.

        Raises
        ------
        InvalidDataSourceConfiguration
            If upload_id is missing.
        """
        if not upload_id:
            raise InvalidDataSourceConfiguration("Upload id is missing.")

        self.upload_id = upload_id
        self.filename = filename
        self._source_config = source_config(upload_id)

    def load(self) -> Graph:
        """
        Returns the uploaded file's graph from the graph cache.

        Returns
        -------
        rdflib.Graph

        Raises
        ------
        DataSourceLoadError
            If the graph is no longer in memory.
        """
        graph = _cache.get(self._source_config)
        if graph is None:
            name = f"'{self.filename}'" if self.filename else "The uploaded file"
            raise DataSourceLoadError(
                f"{name} is no longer available on the server, which keeps "
                f"uploads in memory only (it was restarted, or needed the "
                f"memory for other data). Please upload the file again."
            )
        return graph
