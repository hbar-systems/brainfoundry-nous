"""OPEN-SEAT-1 (2026-11-29): the `seat` gpu profile and gpu.sh's GraphQL door (scripts/gpu/rp_gql.py).
No network, nothing rented: the create body comes from `gpu.sh up seat --dry-run`."""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "gpu"))
import rp_gql  # noqa: E402


def _dry(tmp_path, profile="seat"):
    key = tmp_path / "k"
    key.write_text("x")
    (tmp_path / "k.pub").write_text("ssh-ed25519 AAAA test")
    env = {**os.environ, "GPU_STATE_DIR": str(tmp_path / "st"), "GPU_SSH_KEY": str(key), "GPU_CONFIG": str(tmp_path / "none"),
           "GPU_API": "graphql"}
    r = subprocess.run(["bash", str(ROOT / "scripts" / "gpu" / "gpu.sh"), "up", profile, "--dry-run"],
                       capture_output=True, text=True, env=env, timeout=30)
    line = next(l for l in r.stderr.splitlines() if "(dry run) body: " in l)
    return json.loads(line.split("(dry run) body: ", 1)[1]), r.stderr


def test_seat_profile_puts_the_kill_timer_first_in_the_create_call(tmp_path):
    body, err = _dry(tmp_path)
    cmd = body["dockerStartCmd"]
    assert cmd[:2] == ["bash", "-c"] and cmd[2].startswith("(sleep 16200; runpodctl remove pod $RUNPOD_POD_ID)")
    assert cmd[2].index("selfkill.status") < cmd[2].index("exec /start.sh")
    assert body["cloudType"] == "SECURE" and body["gpuTypeIds"][0] == "NVIDIA H100 80GB HBM3" and body["ports"] == ["22/tcp"]
    assert "through GraphQL" in err and "self-deletes at 270 min" in err


def test_other_profiles_are_unchanged(tmp_path):
    body, _ = _dry(tmp_path, "lab")
    assert "dockerStartCmd" not in body


def test_graphql_create_carries_the_start_command_and_no_key():
    body = {"name": "gpu-seat", "imageName": "img:1", "gpuTypeIds": ["NVIDIA H100 80GB HBM3"], "cloudType": "SECURE",
            "containerDiskInGb": 120, "ports": ["22/tcp"], "env": {"PUBLIC_KEY": "ssh-ed25519 AAAA"},
            "dockerStartCmd": ["bash", "-c", "(sleep 5; runpodctl remove pod $RUNPOD_POD_ID) & exec /start.sh"]}
    q = rp_gql.create_query(body)
    assert "podFindAndDeployOnDemand" in q and 'gpuTypeId: "NVIDIA H100 80GB HBM3"' in q and "cloudType: SECURE" in q
    assert 'dockerArgs: "bash -c \'(sleep 5; runpodctl remove pod $RUNPOD_POD_ID) & exec /start.sh\'"' in q
    assert '{key: "PUBLIC_KEY", value: "ssh-ed25519 AAAA"}' in q


def test_graphql_answers_in_the_rest_shape():
    got = rp_gql.rest_shape("GET", {"data": {"pod": {"id": "p1", "costPerHr": 4.39, "desiredStatus": "RUNNING", "runtime": {"ports": [
        {"ip": "10.0.0.1", "isIpPublic": False, "privatePort": 22, "publicPort": 22, "type": "tcp"},
        {"ip": "203.0.113.9", "isIpPublic": True, "privatePort": 22, "publicPort": 40022, "type": "tcp"}]}}}})
    assert got == {"id": "p1", "costPerHr": 4.39, "desiredStatus": "RUNNING", "publicIp": "203.0.113.9", "portMappings": {"22": 40022}}
    assert rp_gql.rest_shape("POST", {"data": {"podFindAndDeployOnDemand": {"id": "p2", "costPerHr": 4.39}}})["id"] == "p2"
    assert "error" in rp_gql.rest_shape("POST", {"errors": [{"message": "no GPU free"}]})
    assert rp_gql.rest_shape("DELETE", {"data": {"podTerminate": None}})["ok"] is True


def test_transcribe_profile_is_private_and_kills_itself(tmp_path):
    body, err = _dry(tmp_path, "transcribe")   # 2026-12-02: recordings go to this pod only
    assert body["dockerStartCmd"][2].startswith("(sleep 2400; runpodctl remove pod $RUNPOD_POD_ID)")
    assert body["cloudType"] == "SECURE" and body["ports"] == ["22/tcp"]
    env = (ROOT / "scripts/gpu/profiles/transcribe.env").read_text()
    assert "SPOKE=0" in env and "MAX_MIN=30" in env
