from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml


CONFIG_PATH = Path.home() / ".icerc.yaml"


def _resolve_env_vars(value: str) -> str:
    return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), m.group(0)), value)


def _resolve_catalog_props(props: dict[str, Any]) -> dict[str, str]:
    resolved: dict[str, str] = {}
    for k, v in props.items():
        if isinstance(v, str):
            val = _resolve_env_vars(v)
            if not re.search(r"\$\{\w+\}", val):
                resolved[k] = val
        else:
            resolved[k] = str(v)
    return resolved


def load_config() -> dict[str, dict[str, str]]:
    if CONFIG_PATH.exists():
        raw = yaml.safe_load(CONFIG_PATH.read_text())
        catalogs = raw.get("catalogs", {})
        return {name: _resolve_catalog_props(props) for name, props in catalogs.items()}

    uri = os.environ.get("ICEBERG_REST_URI")
    if uri:
        props: dict[str, str] = {"type": "rest", "uri": uri}
        credential = os.environ.get("ICEBERG_CREDENTIAL")
        if credential:
            props["credential"] = credential
        return {"default": props}

    return {}


def get_catalog_props(catalog_name: str | None = None) -> dict[str, str]:
    catalogs = load_config()
    if not catalogs:
        raise SystemExit(
            "No catalog configuration found. "
            "Create ~/.icerc.yaml or set ICEBERG_REST_URI."
        )

    name = catalog_name or os.environ.get("ICE_CATALOG", "default")
    if name not in catalogs:
        available = ", ".join(sorted(catalogs.keys()))
        raise SystemExit(f"Catalog '{name}' not found. Available: {available}")

    return catalogs[name]
