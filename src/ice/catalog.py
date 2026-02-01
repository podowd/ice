from __future__ import annotations

from pyiceberg.catalog import load_catalog
from pyiceberg.table import Table

from ice.config import get_catalog_props
from ice.errors import handle_errors


def get_catalog(catalog_name: str | None = None):
    props = get_catalog_props(catalog_name)
    return load_catalog(name=catalog_name or "default", **props)


@handle_errors
def load_table(table_identifier: str, catalog_name: str | None = None) -> Table:
    catalog = get_catalog(catalog_name)
    return catalog.load_table(table_identifier)
