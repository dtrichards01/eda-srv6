#!/usr/bin/env python3
"""Emit Configlets for mrc-srv6-2p-v42 from collected SRL running JSON.

Collect on .50 first (see ../README.md), copy into ../collected/nodes/, then
run with --local. Fails if a running-config tree is neither emitted nor carved.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

NS = "clab-mrc-srv6-2plane"
NODES = ("leaf-a-p0", "spine-p0", "leaf-b-p0", "leaf-a-p1", "spine-p1", "leaf-b-p1")
# Init + Certz + NodeUser own these. snmp is the clab-injected node-local $aes1$ community.
SYSTEM_CARVE = ("aaa", "tls", "grpc", "grpc-server", "gnsi", "configuration", "ssh", "snmp")
MGMT_IFACES = {"mgmt0", "mgmt0.0", "management0"}
TOP_LEVEL = (
    ".interface",
    ".network-instance",
    ".routing-policy",
    ".bfd",
    ".qos",
    ".acl",
    ".tunnel-interface",
    ".platform",
    ".system",
)
HERE = Path(__file__).resolve().parent
COLLECTED = HERE.parent / "collected" / "nodes"
CONFIGLETS = HERE / "configlets"


def parse_json_blob(text: str) -> Any:
    start = text.find("{")
    if start == -1:
        raise ValueError(text[:400])
    return json.loads(text[start:])


def strip_annotate(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: strip_annotate(v) for k, v in obj.items() if k != "_annotate"}
    if isinstance(obj, list):
        return [strip_annotate(x) for x in obj]
    return obj


def drop_mgmt(ifaces: Any) -> Any:
    if isinstance(ifaces, list):
        return [x for x in ifaces if not (isinstance(x, dict) and x.get("name") in MGMT_IFACES)]
    return ifaces


def jspath_key(path: str, key_name: str, key_val: str) -> str:
    return f'{path}{{.{key_name}=="{key_val}"}}'


def expand_entries(path: str, body: Any) -> list[tuple[str, Any]]:
    """YANG lists need a keyed jspath; a JSON array at .interface fails validate."""
    if isinstance(body, list):
        out: list[tuple[str, Any]] = []
        for item in body:
            if isinstance(item, dict) and item.get("name") is not None:
                out.append((jspath_key(path, "name", str(item["name"])), item))
            elif isinstance(item, dict) and item.get("id") is not None:
                out.append((jspath_key(path, "id", str(item["id"])), item))
            else:
                return [(path, body)]
        return out
    return [(path, body)]


def indent_json(body: Any) -> str:
    blob = json.dumps(body, indent=2)
    return "\n".join("        " + line if line else "" for line in blob.splitlines())


def yang_operation(p: str) -> str:
    """Interface CRs pre-create the ethernet parents and Init pre-creates .system.

    Everything else is absent on first compute, where Update fails with 'does not exist'.
    """
    if p == ".system":
        return "Update"
    if p.startswith('.interface{.name=="ethernet-'):
        return "Update"
    return "Create"


def configlet_yaml(node: str, path: str, body: Any, priority: int) -> str:
    configs = []
    for p, item in expand_entries(path, body):
        configs.append(
            f"""    - path: {p}
      operation: {yang_operation(p)}
      config: |
{indent_json(item)}"""
        )
    safe = re.sub(r"[^a-z0-9-]+", "-", path.strip("."))
    joined = "\n".join(configs)
    return f"""apiVersion: config.eda.nokia.com/v1
kind: Configlet
metadata:
  name: bf-{node}-{safe}
  namespace: {NS}
  labels:
    eda.nokia.com/brownfield: "true"
    eda.nokia.com/os: srl
    eda.nokia.com/node: {node}
spec:
  operatingSystem: srl
  priority: {priority}
  endpointSelectors:
    - eda.nokia.com/brownfield-node={node}
  configs:
{joined}
"""


def emit() -> None:
    CONFIGLETS.mkdir(parents=True, exist_ok=True)
    for old in CONFIGLETS.glob("bf-*.yaml"):
        old.unlink()
    written = 0
    for name in NODES:
        running = strip_annotate(
            parse_json_blob((COLLECTED / f"{name}.running.json").read_text(encoding="utf-8"))
        )
        if not isinstance(running, dict):
            raise SystemExit(f"{name}: running JSON is not an object")
        unknown = sorted(set(running) - {p.strip(".") for p in TOP_LEVEL})
        if unknown:
            raise SystemExit(f"{name}: running trees not handled: {unknown}")
        prio = 50
        for path in TOP_LEVEL:
            body = running.get(path.strip("."))
            if path == ".interface":
                body = drop_mgmt(body)
            if path == ".system" and isinstance(body, dict):
                body = {k: v for k, v in body.items() if k not in SYSTEM_CARVE}
            if not body:
                continue
            text = configlet_yaml(name, path, body, prio)
            prio += 1
            fn = CONFIGLETS / f"bf-{name}-{path.strip('.')}.yaml"
            fn.write_text(text, encoding="utf-8")
            written += 1
            print(f"wrote {fn.name} ({len(text)} bytes)", flush=True)
    print(f"configlets: {written}")


if __name__ == "__main__":
    if "--local" not in sys.argv:
        raise SystemExit("collect on .50 first, then run with --local")
    emit()
