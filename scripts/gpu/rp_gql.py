#!/usr/bin/env python3
"""rp_gql.py: gpu.sh's three RunPod calls over GraphQL (2026-11-29, OPEN-SEAT-1).

    rp_gql.py <keyfile> POST /pods <body.json>     create (podFindAndDeployOnDemand)
    rp_gql.py <keyfile> GET /pods/<id>             read   (pod)
    rp_gql.py <keyfile> DELETE /pods/<id>          delete (podTerminate)

Measured 2026-11-29: rest.runpod.io does not resolve from the brain box (getent and curl, sandbox or not),
while api.runpod.io/graphql answers; the GATE-1b and EVALS-DAY-2 pods were made through GraphQL. gpu.sh
uses this when REST is unreachable (or GPU_API=graphql). It answers in the REST shape gpu.sh reads:
{"id"}, {"id","publicIp","portMappings":{"22":N},"costPerHr"}. The body is gpu.sh's REST body;
"dockerStartCmd" ["bash","-c",CMD] becomes dockerArgs CMD-as-one-string. The key is read from the file,
sent as a header on stdin to curl, never on a command line or in output.
"""
import json
import subprocess
import sys

URL = "https://api.runpod.io/graphql"


def q(s) -> str:
    return json.dumps(str(s))


def create_query(b: dict) -> str:
    gpu = (b.get("gpuTypeIds") or [""])[0]
    env = ", ".join(f"{{key: {q(k)}, value: {q(v)}}}" for k, v in (b.get("env") or {}).items())
    parts = [f"cloudType: {b.get('cloudType', 'SECURE')}", f"gpuCount: {int(b.get('gpuCount', 1))}", "volumeInGb: 0",
             f"containerDiskInGb: {int(b.get('containerDiskInGb', 60))}", f"gpuTypeId: {q(gpu)}", f"name: {q(b.get('name', 'gpu'))}",
             f"imageName: {q(b['imageName'])}", f"ports: {q(','.join(b.get('ports') or ['22/tcp']))}",
             f"supportPublicIp: {'true' if b.get('supportPublicIp', True) else 'false'}", f"env: [{env}]"]
    if b.get("minVcpuCount"):
        parts.append(f"minVcpuCount: {int(b['minVcpuCount'])}")
    if b.get("minMemoryInGb"):
        parts.append(f"minMemoryInGb: {int(b['minMemoryInGb'])}")
    sc = b.get("dockerStartCmd")
    if sc:
        cmd = sc[2] if isinstance(sc, list) and len(sc) == 3 and sc[:2] == ["bash", "-c"] else " ".join(sc)
        parts.append(f"dockerArgs: {q('bash -c ' + _shq(cmd))}")
    return "mutation { podFindAndDeployOnDemand(input: {%s}) { id costPerHr } }" % ", ".join(parts)


def _shq(s: str) -> str:
    return "'" + s.replace("'", "'\"'\"'") + "'"


def read_query(pid: str) -> str:
    return 'query { pod(input: {podId: %s}) { id costPerHr desiredStatus runtime { ports { ip isIpPublic privatePort publicPort type } } } }' % q(pid)


def delete_query(pid: str) -> str:
    return "mutation { podTerminate(input: {podId: %s}) }" % q(pid)


def rest_shape(method: str, data: dict) -> dict:
    d = (data or {}).get("data") or {}
    if method == "POST":
        p = d.get("podFindAndDeployOnDemand") or {}
        return {"id": p["id"], "costPerHr": p.get("costPerHr")} if p.get("id") else {"error": _err(data)}
    if method == "GET":
        p = d.get("pod") or {}
        out = {"id": p.get("id"), "costPerHr": p.get("costPerHr"), "desiredStatus": p.get("desiredStatus")}
        for port in ((p.get("runtime") or {}).get("ports") or []):
            if port.get("isIpPublic") and port.get("privatePort") == 22 and port.get("type") == "tcp":
                out["publicIp"], out["portMappings"] = port.get("ip"), {"22": port.get("publicPort")}
        return {k: v for k, v in out.items() if v is not None}
    return {"ok": "errors" not in (data or {}), "error": _err(data) or None}


def _err(data) -> str:
    return "; ".join(str(e.get("message")) for e in (data or {}).get("errors") or [])[:300]


def call(keyfile: str, query: str) -> dict:
    key = open(keyfile).readline().strip()
    cfg = f'header = "Authorization: Bearer {key}"\nheader = "Content-Type: application/json"\n'
    r = subprocess.run(["curl", "-4", "-s", "-K", "-", "--data-binary", json.dumps({"query": query}), URL],
                       input=cfg, capture_output=True, text=True, timeout=60)
    try:
        return json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        return {"errors": [{"message": "no JSON from RunPod"}]}


def main(argv) -> int:
    keyfile, method, path = argv[1], argv[2], argv[3]
    if method == "POST" and path == "/pods":
        body = json.load(open(argv[4]))
        out = {"error": "no GPU type given"}
        for gpu in body.get("gpuTypeIds") or []:   # GraphQL takes one type per call: preferred first, then the next
            out = rest_shape("POST", call(keyfile, create_query({**body, "gpuTypeIds": [gpu]})))
            if out.get("id"):
                out["gpuTypeId"] = gpu
                break
        print(json.dumps(out))
        return 0 if out.get("id") else 1
    elif method in ("GET", "DELETE") and path.startswith("/pods/"):
        pid = path.split("/")[2]
        query = read_query(pid) if method == "GET" else delete_query(pid)
    else:
        print(json.dumps({"error": f"not a call gpu.sh makes: {method} {path}"}))
        return 2
    print(json.dumps(rest_shape(method, call(keyfile, query))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
