#!/usr/bin/env python3
"""Write NodeUser, TopoNodes, Interfaces and TopoLinks for mrc-srv6-2p-v42.

Descriptions come from collected running JSON so the Interface CRs and the
interface Configlets push the same value.
"""
from __future__ import annotations

import json
from pathlib import Path

NS = "clab-mrc-srv6-2plane"
PROFILE = "mrc-srlinux-26.7.2"
PLATFORM = "7220 IXR-H5-64O"
VERSION = "26.7.2"
HERE = Path(__file__).resolve().parent
COLLECTED = HERE.parent / "collected"

NODES = {
    "leaf-a-p0": ("leaf", "172.31.42.11", "p0"),
    "spine-p0": ("spine", "172.31.42.12", "p0"),
    "leaf-b-p0": ("leaf", "172.31.42.13", "p0"),
    "leaf-a-p1": ("leaf", "172.31.42.21", "p1"),
    "spine-p1": ("spine", "172.31.42.22", "p1"),
    "leaf-b-p1": ("leaf", "172.31.42.23", "p1"),
}
ISLS = [
    ("leaf-a-p0", "ethernet-1/2", "spine-p0", "ethernet-1/1"),
    ("spine-p0", "ethernet-1/2", "leaf-b-p0", "ethernet-1/2"),
    ("leaf-a-p1", "ethernet-1/2", "spine-p1", "ethernet-1/1"),
    ("spine-p1", "ethernet-1/2", "leaf-b-p1", "ethernet-1/2"),
]
# NICs are clab linux nodes, not TopoNodes, so there are no edge TopoLinks.
EDGES = [
    ("leaf-a-p0", "ethernet-1/1"),
    ("leaf-b-p0", "ethernet-1/1"),
    ("leaf-a-p1", "ethernet-1/1"),
    ("leaf-b-p1", "ethernet-1/1"),
]


def running(node: str) -> dict:
    text = (COLLECTED / "nodes" / f"{node}.running.json").read_text(encoding="utf-8")
    return json.loads(text[text.find("{"):])


def description(node: str, iface: str) -> str:
    for item in running(node).get("interface", []):
        if item.get("name") == iface:
            return item.get("description", "")
    raise SystemExit(f"{node} has no {iface} in running config")


def dash(iface: str) -> str:
    return iface.replace("/", "-")


def nodeuser() -> str:
    text = (COLLECTED / "nodeuser.yaml").read_text(encoding="utf-8")
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip() == "name: admin")
    password = next(l.split(": ", 1)[1] for l in lines[start:] if l.strip().startswith("password:"))
    keys = []
    in_keys = False
    for l in lines[start:]:
        s = l.strip()
        if s == "sshPublicKeys:":
            in_keys = True
            continue
        if in_keys:
            if s.startswith("- "):
                keys.append(s[2:])
                continue
            break
    key_lines = "\n".join(f"    - {k}" for k in keys)
    return f"""# Same admin password hash and SSH keys as clab-ai-topo-multi-plane admin NodeUser.
apiVersion: core.eda.nokia.com/v1
kind: NodeUser
metadata:
  name: admin
  namespace: {NS}
spec:
  type: Local
  username: admin
  password: {password}
  sshPublicKeys:
{key_lines}
  groupBindings:
    - groups:
        - sudo
      nodeSelector:
        - containerlab=managedSrl
"""


def toponodes() -> str:
    docs = ["# Do not set spec.onBoarded — Certz must still run via :50052, then NPP :57410."]
    for name, (role, ip, plane) in NODES.items():
        docs.append(f"""apiVersion: core.eda.nokia.com/v1
kind: TopoNode
metadata:
  name: {name}
  namespace: {NS}
  labels:
    containerlab: managedSrl
    eda.nokia.com/role: {role}
    eda.nokia.com/security-profile: managed
    eda.nokia.com/brownfield-node: {name}
    eda.nokia.com/plane: {plane}
    role: {role}
spec:
  nodeProfile: {PROFILE}
  operatingSystem: srl
  platform: {PLATFORM}
  productionAddress:
    ipv4: {ip}/24
  version: {VERSION}""")
    return "\n---\n".join(docs) + "\n"


def interface_cr(node: str, iface: str, role: str) -> str:
    return f"""apiVersion: interfaces.eda.nokia.com/v1
kind: Interface
metadata:
  name: {node}-{dash(iface)}
  namespace: {NS}
  labels:
    eda.nokia.com/role: {role}
spec:
  description: {json.dumps(description(node, iface))}
  enabled: true
  encapType: "Null"
  ethernet:
    stormControl:
      enabled: false
  lldp: true
  members:
    - enabled: true
      interface: {dash(iface)}
      node: {node}
  type: Interface"""


def interfaces() -> str:
    docs = ["# ISL and NIC-facing ports. Untagged subinterface 0 IPv6 is in the interface Configlets."]
    for a, ai, b, bi in ISLS:
        docs.append(interface_cr(a, ai, "interSwitch"))
        docs.append(interface_cr(b, bi, "interSwitch"))
    for n, i in EDGES:
        docs.append(interface_cr(n, i, "edge"))
    return "\n---\n".join(docs) + "\n"


def topolinks() -> str:
    docs = []
    for a, ai, b, bi in ISLS:
        docs.append(f"""apiVersion: core.eda.nokia.com/v1
kind: TopoLink
metadata:
  name: {a}-{dash(ai).replace('ethernet-', 'e')}-{b}-{dash(bi).replace('ethernet-', 'e')}
  namespace: {NS}
  labels:
    eda.nokia.com/role: interSwitch
spec:
  links:
    - type: interSwitch
      local:
        node: {a}
        interface: {dash(ai)}
        interfaceResource: {a}-{dash(ai)}
      remote:
        node: {b}
        interface: {dash(bi)}
        interfaceResource: {b}-{dash(bi)}""")
    return "---\n" + "\n---\n".join(docs) + "\n"


def main() -> None:
    out = {
        "01-nodeuser.yaml": nodeuser(),
        "20-toponodes.yaml": toponodes(),
        "21-interfaces.yaml": interfaces(),
        "22-topolinks.yaml": topolinks(),
    }
    for fn, text in out.items():
        (HERE / fn).write_text(text, encoding="utf-8")
        print(f"wrote {fn}")


if __name__ == "__main__":
    main()
