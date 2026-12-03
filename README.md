# mrc-srv6-2plane — static SRv6 uSID fabric in EDA

This repo is the SRv6 lab. It is not part of `eda-brownfield`. The Configlet takeover method is the same one written up for d3d4 in `Documents/eda-brownfield/d3l-d4-1x1/eda-intent/README.md`.

Two-plane H5 lab from "MRC + SRv6 in a Four-Plane GPU Fabric" v1.1, Appendix C. Static locator routes, no IGP. It was taken into EDA with Configlets on 2026-10-22, with no packet loss.

**Host:** `ubuntu@100.124.186.50`, lab dir `/home/ubuntu/clab-mrc-srv6-2plane/mrc-srv6-2plane-bundle-v4.2/`, containers `clab-mrc-srv6-2p-v42-*`, mgmt `172.31.42.0/24` (bridge `mrc-srv6-v42-mgmt`).
**EDA:** Kind #1 `eda-demo-26-8-2` at `https://100.124.186.50:9443`, namespace `clab-mrc-srv6-2plane`.

| Node | Plane | Mgmt | uN | Locator SID |
|---|---|---|---|---|
| leaf-a-p0 | 0 | .11 | 256 | `5f00:0:100::/48` |
| spine-p0 | 0 | .12 | 512 | `5f00:0:200::/48` |
| leaf-b-p0 | 0 | .13 | 768 | `5f00:0:300::/48` |
| leaf-a-p1 | 1 | .21 | 4352 | `5f00:0:1100::/48` |
| spine-p1 | 1 | .22 | 4608 | `5f00:0:1200::/48` |
| leaf-b-p1 | 1 | .23 | 4864 | `5f00:0:1300::/48` |

## Layout

| Path | Purpose |
|---|---|
| `collected/` | Running config (json and flat) and LLDP per node, plus the ai-topo bootstrap CRs used as templates. Includes node certificates and password hashes, so this repo stays private |
| `eda-intent/emit_configlets.py` | Running JSON to 24 Configlets (`bf-<node>-{interface,network-instance,acl,system}`). Run with `--local` |
| `eda-intent/gen_topology.py` | Generates `01-nodeuser`, `20-toponodes`, `21-interfaces`, `22-topolinks` |
| `eda-intent/0*.yaml` | Namespace, NodeProfile `mrc-srlinux-26.7.2`, Init, NodeGroup |
| `watch-onboard.sh` | Run on `.50`: TopoNode state, deviations, last transactions, ping loss since a UTC time |

The system Configlet carries `srv6`. aaa, tls, grpc, grpc-server, gnsi, configuration, ssh and snmp are carved out, and mgmt0 is stripped. There are no LAGs, so no index pools are needed.

## Apply order

1. Connect Kind to the lab mgmt bridge: `docker network connect --ip 172.31.42.2 mrc-srv6-v42-mgmt eda-demo-26-8-2-control-plane`.
2. Apply `00`, `01`, `02`, `03`, `05`, then `configlets/`, `21-interfaces.yaml` and `22-topolinks.yaml`.
3. Apply one TopoNode as a canary (`spine-p1` carries plane 1 only), wait for Connected/Synced, check pings.
4. Apply the rest of `20-toponodes.yaml`.

Never set `spec.onBoarded: true`. Bootstrap uses eda-discovery `:50052`, then Certz brings up eda-mgmt `:57410`.

## 2026-10-22 result

| Event (UTC) | |
|---|---|
| 11:49:54 | Bootstrap CRs, Configlets, Interfaces, TopoLinks (transactions 187–190 OK) |
| 11:51:13 | TopoNode `spine-p1` (192 OK, Synced in ~90 s) |
| 11:53:35 | Other five TopoNodes (195–196 OK, Synced in ~2 min) |

- About 2,500 pings per stream at 0.2 s intervals across the onboarding window, with 0 lost, on NIC-A↔NIC-B for both planes and on NIC-A to the plane-0 uSIDs `:100::`, `:200::` and `:300::`.
- The IPv6 route tables, `info from state system srv6` and the interface oper state match the pre-onboard capture on all six nodes. Before and after captures are in `/tmp/mrc-bf/{before,after}/` on `.50`.
- 0 deviations; eda-mgmt `:57410` is up on all nodes.
- `srv6-steer` (NIC-A to `2001:db8:0:40::1` via the inline seg6 policy) got 0 replies both before and after onboarding. This is a pre-existing lab issue (doc C.14), not caused by EDA.

## Rollback

```bash
kubectl delete ns clab-mrc-srv6-2plane
kubectl -n eda-system delete namespaces.core.eda.nokia.com clab-mrc-srv6-2plane
docker network disconnect mrc-srv6-v42-mgmt eda-demo-26-8-2-control-plane
```

Do not touch `clab-ai-topo-multi-plane`. After a namespace delete the switches keep the EDA certificates. Redeploy the clab to get back to a first-day state.
