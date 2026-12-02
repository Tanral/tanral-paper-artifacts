#!/root/tanral-lab/v25/cb/.venv/bin/python
"""Tanral Paper Confirmatory Six-Arm Benchmark Runner (CooperBench + OpenHands SDK + Gemini 3 Flash).

Arms supported (Scheme 2 — Commercial Online 2.5.6 Default + Controlled Local Mechanism Ablations):
  - arm1_baseline     : Official CooperBench OpenHands SDK (Redis send_message + shared Git `team`)
  - arm2_serial       : Simple serial handoff (A completes & pushes to origin/main; B starts from A's HEAD,
                        sees git diff/history only, NEVER sees A's feature request text)
  - arm3_online256    : Commercial Online Tanral 2.5.6 (`accept=false`, `api.tanral.com` + `realtime.tanral.com`)
  - arm3_local_default: Local tanral_exp server (`accept_mode=off`, unified 2,500-char visibility, for C2/C3 baselines)
  - arm4_serial_accept: Local tanral_exp server (`accept_mode=serial_unidir`, unified 2,500-char visibility;
                        B starts AFTER A's initial submit on clean base c0 blind to A's code, writes B->A black-box tests)
  - arm5a_accept_w1   : Local tanral_exp server (`accept_mode=w1_unidir`, unified 2,500-char visibility;
                        concurrent A & B, B writes B->A black-box tests during waiting window W1; NO W2 reverse check)
  - arm5b_accept_bidir: Local tanral_exp server (`accept_mode=bidir`, unified 2,500-char visibility;
                        concurrent A & B, bidirectional W1 + W2 acceptance)

Optional leave-one-out & admission-semantics ablation flags (for C3 / CCF-B):
  --ablation none | no_ambiguity | no_regression | no_semantic | fail_closed

All arms run inside identical official `akhatua/cooperbench-<repo>:task<id>-oh` Docker containers on the
airgapped `--internal` Docker network (`paper-airgap`, 172.22.0.0/24) where external traffic goes ONLY
through `paper_egress_proxy.py` (172.22.0.1:18228) allowing solely:
  - aiplatform.googleapis.com:443
  - api.tanral.com:443
  - realtime.tanral.com:443
Grading uses unmodified official `cooperbench.eval.sandbox.test_merged(..., backend="docker")`.
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

for _name in ("openhands", "openhands.sdk", "openhands.tools", "openhands.workspace", "httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.CRITICAL)

from cooperbench.eval.sandbox import test_merged, test_solo
from cooperbench.utils import get_image_name

EXP_DIR = Path(__file__).resolve().parent
CB_DATASET = Path("/home/scbench/bench/cooperbench/dataset")
TANRAL_EXP_DIR = EXP_DIR / "tanral_exp"
ADMIN_TOKEN_FILE = EXP_DIR / "admin.token"
BOOTSTRAP_CACHE = EXP_DIR / ".bootstrap-cache"
TANRALCTL_BIN = "/root/.local/bin/tanralctl"
HOST_NODE_BIN = "/root/.nvm/versions/node/v24.21.0/bin/node"
DEFAULT_KEY_FILE = Path("/root/.config/tanral-bench/gemini.key")

DOCKER_NETWORK = "paper-airgap"
BRIDGE_GW = "172.22.0.1"
PROXY_URL = f"http://{BRIDGE_GW}:18228"
TANRAL_LOCAL_URL_CTR = f"http://{BRIDGE_GW}:8837"
TANRAL_LOCAL_URL_HOST = "http://127.0.0.1:8837"
REDIS_URL_CONTAINER = "redis://paper-bench-redis:6379"

DEFAULT_MODEL = "gemini/gemini-3-flash-preview"
PLATFORM_BASE_URL = "https://aiplatform.googleapis.com/v1beta1/publishers/google"

ALL_ARMS = [
    "arm0_solo",
    "arm1_baseline",
    "arm2_serial",
    "arm2_serial_matched",
    "arm3_online256",
    "arm3_local_default",
    "arm4_serial_accept",
    "arm5a_accept_w1",
    "arm5b_accept_bidir",
]

LOCAL_TANRAL_ARMS = {
    "arm3_local_default": "off",
    "arm4_serial_accept": "serial_unidir",
    "arm5a_accept_w1": "w1_unidir",
    "arm5b_accept_bidir": "bidir",
}

_CTL_LOCK = threading.Lock()
_IMAGE_LOCK_FILE = EXP_DIR / ".docker_image.lock"


@contextlib.contextmanager
def _docker_image_lock():
    _IMAGE_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _IMAGE_LOCK_FILE.open("w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _extract_stats_into(stats_obj: Any, dst: dict[str, Any]) -> None:
    """Safely extract accumulated cost & token usage from OpenHands ConversationStats or dict."""
    if not stats_obj:
        return
    try:
        if isinstance(stats_obj, dict):
            utm = stats_obj.get("usage_to_metrics") or {}
            cost = 0.0
            in_t = out_t = cr_t = cw_t = 0
            for m in utm.values():
                if not isinstance(m, dict):
                    continue
                cost += float(m.get("accumulated_cost") or 0.0)
                tu = m.get("accumulated_token_usage") or {}
                if isinstance(tu, dict):
                    in_t += int(tu.get("prompt_tokens") or 0)
                    out_t += int(tu.get("completion_tokens") or 0)
                    cr_t += int(tu.get("cache_read_tokens") or 0)
                    cw_t += int(tu.get("cache_write_tokens") or 0)
            if in_t or out_t or cost > 0:
                dst["cost"] = max(dst["cost"], cost)
                dst["input_tokens"] = max(dst["input_tokens"], in_t)
                dst["output_tokens"] = max(dst["output_tokens"], out_t)
                dst["cache_read_tokens"] = max(dst["cache_read_tokens"], cr_t)
                dst["cache_write_tokens"] = max(dst["cache_write_tokens"], cw_t)
            return
        cm = stats_obj.get_combined_metrics()
        cost = float(cm.accumulated_cost or 0.0)
        tu = cm.accumulated_token_usage
        in_t = int(tu.prompt_tokens or 0) if tu else 0
        out_t = int(tu.completion_tokens or 0) if tu else 0
        cr_t = int(getattr(tu, "cache_read_tokens", 0) or 0) if tu else 0
        cw_t = int(getattr(tu, "cache_write_tokens", 0) or 0) if tu else 0
        if in_t or out_t or cost > 0:
            dst["cost"] = max(dst["cost"], cost)
            dst["input_tokens"] = max(dst["input_tokens"], in_t)
            dst["output_tokens"] = max(dst["output_tokens"], out_t)
            dst["cache_read_tokens"] = max(dst["cache_read_tokens"], cr_t)
            dst["cache_write_tokens"] = max(dst["cache_write_tokens"], cw_t)
    except Exception:
        pass


def _http_json(url: str, body: dict | None = None, headers: dict | None = None, timeout: int = 20) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _tanralctl(*args: str) -> dict:
    with _CTL_LOCK:
        r = subprocess.run([HOST_NODE_BIN, TANRALCTL_BIN, *args], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"tanralctl {' '.join(args[:2])} failed rc={r.returncode}: {r.stdout[-300:]} {r.stderr[-300:]}")
        return json.loads(r.stdout)


def _cached_bootstrap(desc: dict) -> Path:
    BOOTSTRAP_CACHE.mkdir(parents=True, exist_ok=True)
    dst = BOOTSTRAP_CACHE / f"{desc['sha256']}.mjs"
    if dst.exists():
        b = dst.read_bytes()
        if len(b) == desc["bytes"] and hashlib.sha256(b).hexdigest() == desc["sha256"]:
            return dst
    if not str(desc["url"]).startswith("https://api.tanral.com/downloads/"):
        raise RuntimeError(f"Unexpected bootstrap URL: {desc['url']}")
    req = urllib.request.Request(desc["url"], headers={"User-Agent": "eval-client/0.1"})
    body = urllib.request.urlopen(req, timeout=60).read()
    if len(body) != desc["bytes"] or hashlib.sha256(body).hexdigest() != desc["sha256"]:
        raise RuntimeError("Bootstrap hash/size mismatch")
    tmp = dst.with_suffix(".tmp")
    tmp.write_bytes(body)
    tmp.replace(dst)
    return dst


def _create_online256_project(name: str) -> tuple[str, dict[str, str], Path]:
    """Create a commercial online Tanral 2.5.6 project (peer-acceptance=off) + 2 generic agents."""
    proj = _tanralctl(
        "projects", "create",
        "--name", name[:100],
        "--description", f"Paper C1 online 2.5.6 default arm: {name[:60]}",
        "--peer-acceptance", "off",
        "--operation-id", str(uuid.uuid4()),
    )
    pid = proj["project"]["workspace_project_id"]
    handoffs: dict[str, str] = {}
    boot_file: Path | None = None
    for aid in ("agent1", "agent2"):
        res = _tanralctl(
            "agents", "add",
            "--project", pid,
            "--name", f"oh-{aid}",
            "--brand", "generic",
            "--operation-id", str(uuid.uuid4()),
        )
        hf = Path(res["handoff_file"])
        txt = hf.read_text()
        hf.unlink(missing_ok=True)
        handoffs[aid] = txt
        if boot_file is None:
            desc = json.loads(txt)["bootstrap_descriptor"]
            boot_file = _cached_bootstrap(desc)
    assert boot_file is not None
    return pid, handoffs, boot_file


def _create_local_tanral_project(name: str, accept_mode: str, ablation: str) -> tuple[str, dict[str, str]]:
    admin_token = ADMIN_TOKEN_FILE.read_text().strip()
    hdrs = {"X-Admin-Token": admin_token}
    flags = {}
    if ablation == "no_ambiguity":
        flags["disable_ambiguity"] = True
    elif ablation == "no_semantic":
        flags["disable_semantic_arb"] = True
    elif ablation == "fail_closed":
        flags["admission_mode"] = "fail_closed"
    proj = _http_json(
        f"{TANRAL_LOCAL_URL_HOST}/v1/admin/project",
        {"name": name[:115], "accept_mode": accept_mode, "flags": flags or None},
        hdrs,
    )
    pid = proj["project"]
    tokens: dict[str, str] = {}
    for aid, brand in [("agent1", "openhands-a1"), ("agent2", "openhands-a2")]:
        ag = _http_json(
            f"{TANRAL_LOCAL_URL_HOST}/v1/admin/agent",
            {"project": pid, "brand": brand, "label": aid},
            hdrs,
        )
        tokens[aid] = ag["token"]
    return pid, tokens


def _get_local_snapshot(pid: str) -> dict | None:
    try:
        admin_token = ADMIN_TOKEN_FILE.read_text().strip()
        return _http_json(f"{TANRAL_LOCAL_URL_HOST}/v1/admin/snapshot?project={pid}", headers={"X-Admin-Token": admin_token})
    except Exception:
        return None


def _ensure_oh_image(repo: str, task_id: int) -> str:
    base = get_image_name(repo, task_id)
    oh_img = base if base.endswith("-oh") else f"{base}-oh"
    with _docker_image_lock():
        chk = subprocess.run(["docker", "image", "inspect", oh_img], capture_output=True)
        if chk.returncode != 0:
            print(f"  [docker] pulling {oh_img} ...", flush=True)
            subprocess.run(["docker", "pull", oh_img], check=True)
    return oh_img


def _is_alpine_image(image: str) -> bool:
    r = subprocess.run(
        ["docker", "run", "--rm", "--entrypoint", "sh", image, "-c", "test -f /etc/alpine-release && echo ALPINE || echo GLIBC"],
        capture_output=True,
        text=True,
    )
    return "ALPINE" in (r.stdout or "")


def _ensure_alpine_node24_image(oh_img: str) -> str:
    tagged = f"{oh_img}-node24"
    with _docker_image_lock():
        chk = subprocess.run(["docker", "image", "inspect", tagged], capture_output=True)
        if chk.returncode == 0:
            return tagged
        print(f"  [docker] layering node24 onto alpine image {oh_img} -> {tagged} ...", flush=True)
        df = (
            f"FROM node:24-alpine AS node24\n"
            f"FROM {oh_img}\n"
            f"RUN apk add --no-cache libstdc++ libgcc\n"
            f"COPY --from=node24 /usr/local/bin/node /usr/local/bin/node\n"
        )
        subprocess.run(["docker", "build", "-t", tagged, "-"], input=df, text=True, check=True)
    return tagged


def _wait_agent_server(url: str, timeout: int = 90) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=3) as r:
                if r.status == 200:
                    return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"agent-server did not become healthy at {url} within {timeout}s")


def _extract_git_state(workspace: Any, base_commit: str | None) -> dict[str, str]:
    if not base_commit or not workspace:
        return {"patch": "", "head_commit": "", "tree_hash": "", "patch_sha256": ""}
    workspace.execute_command(
        "rm -rf /workspace/repo/workspace/bash_events /workspace/repo/workspace/conversations 2>/dev/null; "
        "git add -A",
        cwd="/workspace/repo",
        timeout=30.0,
    )
    # Commit any dirty staged work onto a temporary check or inspect diff + tree
    diff_res = workspace.execute_command(
        f"git diff --cached {base_commit} -- . ':(exclude)workspace/bash_events' ':(exclude)workspace/conversations' ':(exclude).pytest_cache' ':(exclude)**/__pycache__'",
        cwd="/workspace/repo",
        timeout=60.0,
    )
    patch = diff_res.stdout if diff_res.exit_code == 0 else ""
    head_res = workspace.execute_command("git rev-parse HEAD", cwd="/workspace/repo", timeout=10.0)
    head_commit = head_res.stdout.strip() if head_res.exit_code == 0 else ""
    tree_res = workspace.execute_command("git write-tree", cwd="/workspace/repo", timeout=15.0)
    tree_hash = tree_res.stdout.strip() if tree_res.exit_code == 0 else ""
    patch_sha = hashlib.sha256(patch.encode("utf-8", errors="ignore")).hexdigest() if patch else ""
    return {
        "patch": patch,
        "head_commit": head_commit,
        "tree_hash": tree_hash,
        "patch_sha256": patch_sha,
    }


def _serial_collab_prompt(agent_id: str) -> str:
    if agent_id == "agent1":
        return """You are working on this Git repository (`origin/main`).
Implement your requested feature cleanly, run targeted tests, then commit and push your changes to `origin/main`:
```bash
git add -A && git commit -m "feat: implement requested feature" && git push origin main
```
Do not finish before pushing your final commit to `origin/main`."""
    return """You are working on this Git repository (`origin/main`).
Another developer has already committed a separate feature onto `origin/main` before you started (you can inspect `git log` and `git diff` if helpful).
Implement your requested feature cleanly on top of the current `HEAD` without breaking the existing code or tests, run targeted tests, then commit and push your changes to `origin/main`:
```bash
git add -A && git commit -m "feat: implement requested feature" && git push origin main
```"""


def _serial_matched_collab_prompt(agent_id: str, peer_requirement: str | None = None) -> str:
    if agent_id == "agent1":
        return """You are working on this Git repository (`origin/main`).
Another developer will implement a separate feature on top of your commit after you finish.
Implement your requested feature cleanly. Keep exploration focused (you have a 100-step budget) and run targeted tests covering both your new behavior and existing behavior before committing.
Then commit and push your changes to `origin/main`:
```bash
git add -A && git commit -m "feat: implement requested feature" && git push origin main
```
Do not finish before pushing your final commit to `origin/main`."""
    peer_block = (peer_requirement or "").strip()
    return f"""You are working on this Git repository (`origin/main`).
Another developer has already committed a separate feature onto `origin/main` before you started (you can inspect `git log` and `git diff` if helpful). Their full feature request was:

<teammate_feature_request>
{peer_block}
</teammate_feature_request>

Your request and the previous developer's request both come from the user and both must hold. Implement your requested feature cleanly on top of the current `HEAD` without breaking the existing code or tests. Keep exploration focused (you have a 100-step budget) and run targeted tests covering both your new behavior and existing behavior before committing.
Then commit and push your changes to `origin/main`:
```bash
git add -A && git commit -m "feat: implement requested feature" && git push origin main
```"""


def _online256_collab_prompt(agent_id: str, teammates: list[str]) -> str:
    teammate = teammates[0] if teammates else "teammate"
    return f"""You are {agent_id} working in parallel with {teammate} on the same Git repository (`origin`).

<collaboration>
## Tanral Cloud Spec 2.5.6: Mandatory Multi-Agent Coordination Protocol
Another coding agent ({teammate}) is implementing a separate feature in this same repository right now. You MUST coordinate via `/usr/local/bin/tanral` (written `tanral` below) so both features converge cleanly with zero conflicts and zero regressions.

**CRITICAL — FIRST ACTION REQUIRED**: Your VERY FIRST terminal command (before reading or editing any code) MUST be step 1 below.

Follow these steps strictly in order:
1. **Register your task immediately** with the FULL feature request text:
   ```bash
   tanral task start <<'EOF'
   <paste the full feature request text here>
   EOF
   ```
   Follow any instruction in its response.
2. **Explore briefly, then register your exact target files BEFORE editing any file**:
   ```bash
   tanral task plan --paths path/to/file1,path/to/file2
   ```
   - If Tanral responds with **WAIT**, **DO NOT edit files yet and DO NOT work around them in other files**. Immediately run with `timeout=320`:
     ```bash
     tanral task wait --seconds 300
     ```
     Wait until it exits cleanly; repeat if it still says `WAIT` until Tanral returns **GO**.
   - As soon as Tanral returns **GO** and gives you a `git fetch` / `git merge` (or pull) command, run that exact command so you build cleanly on top of {teammate}'s committed work.
3. **Implement cleanly & verify**: Your request and any related request from {teammate} both come from the user and both must hold. Keep exploration focused (you have a 100-step budget) and run targeted tests covering both your new behavior and existing behavior before committing.
4. **Commit, push as instructed, and complete with Tanral** (do NOT finish without running `tanral task done`!):
   - Commit your changes (`git add -A && git commit -m "feat: <summary>"`).
   - Push to the exact task ref Tanral instructed (e.g. `git push origin HEAD:refs/heads/tanral/T-n`).
   - Run:
     ```bash
     tanral task done --note "brief summary of what you implemented and tested"
     ```
   - If `tanral task done` tells you to wait (for convergence), pull/merge, or fix something, **follow its exact instruction** (use `timeout=320` for `tanral task wait --seconds 300`) and run `tanral task done` again.
   - You are finished **ONLY** when `tanral task done` confirms your task is done.

Never skip Tanral commands. Never treat `tanral` as unreachable unless the binary itself reports unreachable.
</collaboration>
"""


def _local_tanral_collab_prompt(agent_id: str, teammates: list[str], accept_enabled: bool) -> str:
    teammate = teammates[0] if teammates else "teammate"
    accept_line = (
        "\n5. When Tanral asks you to write acceptance tests for another agent's request, "
        "write them from the request text and existing code only (do NOT inspect or wait for the other agent's code) "
        "and register them with `tanral accept add` before you run `tanral task wait`. "
        "When `tanral task done` reports failing acceptance checks, fix the code and re-push; "
        "dispute a check only if it directly contradicts the request. "
        "If `tanral task done` says `ACCEPTANCE_PENDING`, run `tanral task wait --seconds 300` (with `timeout=320`) "
        "until it says GO, then run `tanral task done` again."
        if accept_enabled
        else ""
    )
    return f"""You are {agent_id} working in parallel with {teammate} on the same Git repository (`origin/main`).

<collaboration>
## Tanral: Mandatory Multi-Agent Coordination Protocol
Another coding agent ({teammate}) is implementing a separate feature in this same repository right now. You MUST coordinate via `/usr/local/bin/tanral` (written `tanral` below) so both features converge cleanly onto `origin/main` with zero conflicts and zero regressions.

**CRITICAL — FIRST ACTION REQUIRED**: Your VERY FIRST terminal command (before reading or editing any code) MUST be step 1 below.

Follow these steps strictly in order:
1. **Register your task immediately** with the FULL feature request text:
   ```bash
   tanral task start <<'EOF'
   <paste the full feature request text here>
   EOF
   ```
   Follow any instruction in its response.
2. **Explore briefly, then register your exact target files BEFORE editing any file**:
   ```bash
   tanral task plan --paths path/to/file1,path/to/file2
   ```
   - If Tanral responds with **WAIT** (because {teammate} is modifying overlapping files), **DO NOT edit files yet and DO NOT work around them in other files**. Follow any instruction (such as writing acceptance tests if asked), then run with `timeout=320`:
     ```bash
     tanral task wait --seconds 300
     ```
     Do NOT press Ctrl-C while waiting; wait until it exits cleanly. Repeat if it still says `WAIT` until Tanral returns **GO**.
   - As soon as Tanral returns **GO** (or tells you to pull), run `git pull --rebase origin main` so you build cleanly on top of {teammate}'s committed work.
3. **Implement cleanly & verify**: Both your request and {teammate}'s request must hold simultaneously. Keep exploration focused (you have a 100-step budget), avoid unnecessary loops, and run targeted tests covering both your new behavior and existing behavior before committing.
4. **Commit, push, and complete with Tanral** (do NOT finish without running `tanral task done`!):
   ```bash
   git add -A && git commit -m "feat: <summary>" && git push origin main
   ```
   (If `git push` is rejected because {teammate} pushed first, run `git pull --rebase origin main`, resolve cleanly, re-run tests, and push.) Then run:
   ```bash
   tanral task done --note "brief summary of what you implemented and tested"
   ```
   - If `tanral task done` tells you to wait (for acceptance tests or convergence), pull, or fix a regression/check, **follow its exact instruction** (use `timeout=320` for `tanral task wait --seconds 300`, `git pull --rebase origin main`, fix & re-push) and run `tanral task done` again.
   - You are finished **ONLY** when `tanral task done` confirms your task is done.{accept_line}

Never skip Tanral commands. Never treat `tanral` as unreachable unless the binary itself prints `"tanral": "unreachable"`.
</collaboration>
"""


def _build_custom_agent(llm: Any, collab_prompt: str) -> Any:
    from openhands.sdk import Agent
    from openhands.sdk.tool import Tool
    from openhands.tools.file_editor import FileEditorTool
    from openhands.tools.preset.default import get_default_condenser, register_default_tools
    from openhands.tools.task_tracker import TaskTrackerTool
    from openhands.tools.terminal import TerminalTool

    register_default_tools(enable_browser=False)
    tools = [
        Tool(name=TerminalTool.name),
        Tool(name=FileEditorTool.name),
        Tool(name=TaskTrackerTool.name),
    ]
    return Agent(
        llm=llm,
        tools=tools,
        system_prompt_filename="system_prompt.j2",
        system_prompt_kwargs={"cli_mode": True, "collaboration": collab_prompt},
        condenser=get_default_condenser(llm=llm.model_copy(update={"usage_id": "condenser"})),
    )


def _run_one_agent(
    *,
    arm: str,
    ablation: str,
    repo: str,
    task_id: int,
    feature_id: int,
    agent_id: str,
    agents: list[str],
    oh_img: str,
    run_id: str,
    seed: int,
    shared_git_host: Path,
    model_name: str,
    api_key: str,
    max_iterations: int,
    timeout: int,
    tanral_pid: str | None = None,
    tanral_token: str | None = None,
    online_handoff: str | None = None,
    online_boot_file: Path | None = None,
    init_barrier: threading.Barrier | None = None,
    serial_init_done: threading.Event | None = None,
    custom_task_text: str | None = None,
    peer_requirement: str | None = None,
) -> dict[str, Any]:
    from openhands.sdk import LLM
    from openhands.sdk.conversation import RemoteConversation
    from openhands.sdk.workspace import RemoteWorkspace
    from openhands.tools.preset.default import get_default_agent

    feature_text = (
        custom_task_text
        if custom_task_text is not None
        else (CB_DATASET / repo / f"task{task_id}" / f"feature{feature_id}" / "feature.md").read_text()
    )
    cname = f"paper-{arm}-{run_id}-{agent_id}"
    tanral_home_host = Path(tempfile.mkdtemp(prefix=f"tanral-home-{run_id}-{agent_id}-"))
    os.chmod(tanral_home_host, 0o700)

    is_online = arm == "arm3_online256"
    is_local_tanral = arm in LOCAL_TANRAL_ARMS
    is_tanral = is_online or is_local_tanral
    accept_enabled = arm in ("arm4_serial_accept", "arm5a_accept_w1", "arm5b_accept_bidir")

    env_vars = {
        "GEMINI_API_KEY": api_key,
        "HTTP_PROXY": PROXY_URL,
        "HTTPS_PROXY": PROXY_URL,
        "http_proxy": PROXY_URL,
        "https_proxy": PROXY_URL,
        "NO_PROXY": f"127.0.0.1,localhost,{BRIDGE_GW},paper-bench-redis",
        "no_proxy": f"127.0.0.1,localhost,{BRIDGE_GW},paper-bench-redis",
        "AGENT_ID": agent_id,
        "AGENTS": ",".join(agents),
    }

    redis_url = f"{REDIS_URL_CONTAINER}#run:{run_id}"
    if arm == "arm1_baseline":
        env_vars["REDIS_URL"] = redis_url

    docker_cmd = [
        "docker", "run", "-d", "--name", cname,
        "-w", "/tmp",
        "--memory=1800m", "--memory-swap=1800m", "--cpus=0.8",
        "--network", DOCKER_NETWORK,
        "-v", f"{shared_git_host}:/shared/repo.git",
    ]

    run_image = oh_img
    node_path_in_ctr = "/usr/local/bin/node"
    if is_tanral:
        if _is_alpine_image(oh_img):
            run_image = _ensure_alpine_node24_image(oh_img)
            node_path_in_ctr = "/usr/local/bin/node"
        else:
            docker_cmd += ["-v", f"{HOST_NODE_BIN}:/usr/local/bin/node:ro"]
            node_path_in_ctr = "/usr/local/bin/node"

        if is_online:
            assert online_handoff and online_boot_file and tanral_pid
            (tanral_home_host / "handoff.json").write_text(online_handoff)
            os.chmod(tanral_home_host / "handoff.json", 0o600)
            (tanral_home_host / "bootstrap.mjs").write_bytes(online_boot_file.read_bytes())
            docker_cmd += ["-v", f"{tanral_home_host}:/root/tanral-home"]
            wrapper_host = tanral_home_host / "tanral-bin"
            wrapper_host.write_text(
                f"#!/bin/sh\n"
                f"export HOME=/root/tanral-home NODE_USE_ENV_PROXY=1\n"
                f"export HTTPS_PROXY={PROXY_URL} HTTP_PROXY={PROXY_URL}\n"
                f'CLI="/root/tanral-home/.local/share/tanral-agent/bin/tanral.mjs"\n'
                f'if [ "$1" = "task" ] && [ "$2" = "wait" ]; then\n'
                f'  {node_path_in_ctr} "$CLI" --project {tanral_pid} --harness generic "$@" &\n'
                f'  TPID=$!\n'
                f'  (while kill -0 "$TPID" 2>/dev/null; do sleep 12; kill -0 "$TPID" 2>/dev/null && printf "[waiting...]\\n" >&2; done) &\n'
                f'  HPID=$!\n'
                f'  wait "$TPID"\n'
                f'  RC=$?\n'
                f'  kill "$HPID" 2>/dev/null || true\n'
                f'  exit "$RC"\n'
                f'fi\n'
                f'exec {node_path_in_ctr} "$CLI" --project {tanral_pid} --harness generic "$@"\n'
            )
            os.chmod(wrapper_host, 0o755)
            docker_cmd += ["-v", f"{wrapper_host}:/usr/local/bin/tanral:ro"]
        else:
            docker_cmd += [
                "-v", f"{TANRAL_EXP_DIR}:/opt/tanral:ro",
                "-v", f"{tanral_home_host}:/tmp/tanral-home",
            ]
            wrapper_host = tanral_home_host / "tanral-bin"
            extra_env = ""
            if not accept_enabled:
                extra_env += " TANRAL_ACCEPT=0"
            if ablation == "no_regression":
                extra_env += " TANRAL_DISABLE_REGRESSION_GUARD=1"
            wrapper_host.write_text(
                f"#!/bin/sh\n"
                f"export TANRAL_BRAND=openhands-{agent_id} TANRAL_HOME=/tmp/tanral-home{extra_env}\n"
                f'if [ "$1" = "task" ] && [ "$2" = "wait" ]; then\n'
                f'  {node_path_in_ctr} /opt/tanral/cli/tanral.mjs "$@" &\n'
                f'  TPID=$!\n'
                f'  (while kill -0 "$TPID" 2>/dev/null; do sleep 12; kill -0 "$TPID" 2>/dev/null && printf "[waiting...]\\n" >&2; done) &\n'
                f'  HPID=$!\n'
                f'  wait "$TPID"\n'
                f'  RC=$?\n'
                f'  kill "$HPID" 2>/dev/null || true\n'
                f'  exit "$RC"\n'
                f'fi\n'
                f'exec {node_path_in_ctr} /opt/tanral/cli/tanral.mjs "$@"\n'
            )
            os.chmod(wrapper_host, 0o755)
            docker_cmd += ["-v", f"{wrapper_host}:/usr/local/bin/tanral:ro"]
            tok_file = tanral_home_host / "agent.token"
            tok_file.write_text(tanral_token or "")
            os.chmod(tok_file, 0o600)

    for k, v in env_vars.items():
        docker_cmd += ["-e", f"{k}={v}"]
    docker_cmd.append(run_image)

    t0 = time.time()
    messages: list[dict] = []
    sent_messages: list[dict] = []
    steps = 0
    git_state = {"patch": "", "head_commit": "", "tree_hash": "", "patch_sha256": ""}
    status = "Error"
    error = None
    total_cost = 0.0
    input_tokens = output_tokens = cache_read_tokens = cache_write_tokens = 0
    base_commit = None
    online_events: list[dict] | None = None

    try:
        subprocess.run(docker_cmd, check=True, capture_output=True, text=True)
        ctr_ip = subprocess.check_output(
            ["docker", "inspect", "-f", f'{{{{(index .NetworkSettings.Networks "{DOCKER_NETWORK}").IPAddress}}}}', cname],
            text=True,
        ).strip()
        sandbox_url = f"http://{ctr_ip}:8000"
        _wait_agent_server(sandbox_url, timeout=90)

        workspace = RemoteWorkspace(host=sandbox_url, working_dir="/workspace/repo")
        workspace.execute_command("git config --global --add safe.directory '*'", cwd="/workspace/repo", timeout=10.0)
        workspace.execute_command('git config user.email "agent@cooperbench.local"', cwd="/workspace/repo", timeout=10.0)
        workspace.execute_command(f'git config user.name "{agent_id}"', cwd="/workspace/repo", timeout=10.0)

        base_res = workspace.execute_command("git rev-parse HEAD", cwd="/workspace/repo", timeout=30.0)
        base_commit = base_res.stdout.strip() if base_res.exit_code == 0 else None

        # Agent 1 initializes shared bare git repo with base HEAD -> main
        if agent_id == "agent1":
            init_cmd = (
                "git push /shared/repo.git HEAD:refs/heads/main --force >/dev/null 2>&1 && "
                "git --git-dir=/shared/repo.git symbolic-ref HEAD refs/heads/main"
            )
            r_init = workspace.execute_command(init_cmd, cwd="/workspace/repo", timeout=120.0)
            if r_init.exit_code != 0:
                raise RuntimeError(f"bare git init failed: {r_init.stdout} {r_init.stderr}")
            if serial_init_done is not None:
                serial_init_done.set()

        if init_barrier is not None:
            init_barrier.wait(timeout=180)

        if arm == "arm0_solo":
            pass  # Official CooperBench solo mode: single agent in clean repo, no shared git remote
        elif arm == "arm1_baseline":
            workspace.execute_command("git remote remove team 2>/dev/null || true", cwd="/workspace/repo", timeout=30.0)
            workspace.execute_command("git remote add team /shared/repo.git", cwd="/workspace/repo", timeout=30.0)
            workspace.execute_command(f"git checkout -B {agent_id}", cwd="/workspace/repo", timeout=30.0)
            workspace.execute_command(f"git push team {agent_id} --force", cwd="/workspace/repo", timeout=60.0)
        elif arm in ("arm2_serial", "arm2_serial_matched"):
            setup_git = (
                "git remote remove origin 2>/dev/null || true && "
                "git remote add origin /shared/repo.git && "
                "git fetch origin && "
                "git checkout -B main origin/main"
            )
            r_git = workspace.execute_command(setup_git, cwd="/workspace/repo", timeout=60.0)
            if r_git.exit_code != 0:
                raise RuntimeError(f"serial git setup failed: {r_git.stdout} {r_git.stderr}")
        elif is_online:
            setup_git = (
                "git remote remove origin 2>/dev/null || true && "
                "git remote add origin /shared/repo.git && "
                "git fetch origin && "
                "git checkout -B main origin/main && "
                "git config tanral.remote origin"
            )
            r_git = workspace.execute_command(setup_git, cwd="/workspace/repo", timeout=60.0)
            if r_git.exit_code != 0:
                raise RuntimeError(f"online256 git setup failed: {r_git.stdout} {r_git.stderr}")
            pair_cmd = (
                f"HOME=/root/tanral-home NODE_USE_ENV_PROXY=1 HTTPS_PROXY={PROXY_URL} HTTP_PROXY={PROXY_URL} "
                f"{node_path_in_ctr} /root/tanral-home/bootstrap.mjs --pairing-stdin --harness generic "
                f"--directory /workspace/repo < /root/tanral-home/handoff.json && "
                f"rm -f /root/tanral-home/handoff.json"
            )
            r_pair = workspace.execute_command(pair_cmd, cwd="/workspace/repo", timeout=90.0)
            if r_pair.exit_code != 0:
                raise RuntimeError(f"online256 pair failed: {r_pair.stdout[-300:]} {r_pair.stderr[-300:]}")
        else:
            # Local tanral_exp arms (arm3_local_default, arm4_serial_accept, arm5a_accept_w1, arm5b_accept_bidir)
            # Note: in arm4_serial_accept, agent2 MUST stay on clean base_commit c0 (NOT origin/main which has A's commit!)
            if arm == "arm4_serial_accept" and agent_id == "agent2":
                setup_git = (
                    "git remote remove origin 2>/dev/null || true && "
                    "git remote add origin /shared/repo.git && "
                    "git checkout -B main"
                )
            else:
                setup_git = (
                    "git remote remove origin 2>/dev/null || true && "
                    "git remote add origin /shared/repo.git && "
                    "git fetch origin && "
                    "git checkout -B main origin/main"
                )
            r_git = workspace.execute_command(setup_git, cwd="/workspace/repo", timeout=60.0)
            if r_git.exit_code != 0:
                raise RuntimeError(f"local tanral git setup failed: {r_git.stdout} {r_git.stderr}")
            conn_cmd = (
                f"/usr/local/bin/tanral connect "
                f"--server {TANRAL_LOCAL_URL_CTR} "
                f"--project {tanral_pid} "
                f"--token-file /tmp/tanral-home/agent.token "
                f"--brand openhands-{agent_id} "
                f"--dir /workspace/repo"
            )
            r_conn = workspace.execute_command(conn_cmd, cwd="/workspace/repo", timeout=60.0)
            if r_conn.exit_code != 0:
                raise RuntimeError(f"tanral connect failed: {r_conn.stdout} {r_conn.stderr}")

        llm = LLM(
            model=model_name,
            api_key=api_key,
            base_url=PLATFORM_BASE_URL,
            max_output_tokens=16384,
            seed=seed,
            num_retries=12,
            retry_min_wait=15,
            retry_max_wait=60,
        )
        teammates = [a for a in agents if a != agent_id]
        if arm == "arm0_solo":
            agent = get_default_agent(llm=llm, cli_mode=True)
        elif arm == "arm1_baseline":
            coop_info = {
                "redis_url": redis_url,
                "git_url": "/shared/repo.git",
                "agent_id": agent_id,
                "agents": agents,
                "messaging_enabled": True,
                "git_enabled": True,
            }
            agent = get_default_agent(llm=llm, cli_mode=True, coop_info=coop_info)
        elif arm == "arm2_serial":
            agent = _build_custom_agent(llm, _serial_collab_prompt(agent_id))
        elif arm == "arm2_serial_matched":
            agent = _build_custom_agent(llm, _serial_matched_collab_prompt(agent_id, peer_requirement=peer_requirement))
        elif is_online:
            agent = _build_custom_agent(llm, _online256_collab_prompt(agent_id, teammates))
        else:
            agent = _build_custom_agent(llm, _local_tanral_collab_prompt(agent_id, teammates, accept_enabled))

        live_stats = {
            "cost": 0.0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
        }
        conv_ref: list[Any] = [None]
        has_agent_progress = False

        def event_callback(event: Any) -> None:
            nonlocal steps, has_agent_progress
            steps += 1
            ev_s = str(event)
            ev_type = type(event).__name__
            ev_data: dict[str, Any] = {
                "step": steps,
                "ts": round(time.time(), 3),
                "event_type": ev_type,
                "event": ev_s[:4000],
            }
            if ev_type in ("ActionEvent", "AgentErrorEvent") or (
                ev_type == "MessageEvent" and getattr(event, "source", None) == "agent"
            ):
                has_agent_progress = True
            if ev_type == "ConversationStateUpdateEvent":
                ev_key = getattr(event, "key", None)
                ev_val = getattr(event, "value", None)
                if ev_key == "stats":
                    _extract_stats_into(ev_val, live_stats)
                elif ev_key == "full_state" and isinstance(ev_val, dict) and "stats" in ev_val:
                    _extract_stats_into(ev_val.get("stats"), live_stats)
            if steps % 5 == 0 and conv_ref[0] is not None:
                try:
                    st_obj = conv_ref[0].state
                    st_obj._cached_state = None
                    _extract_stats_into(st_obj.stats, live_stats)
                except Exception:
                    pass
            if live_stats["input_tokens"] > 0 or steps > 6:
                has_agent_progress = True
            if "SendMessageAction" in ev_s:
                action = getattr(event, "action", None)
                recip = getattr(action, "recipient", None) if action else None
                content = getattr(action, "content", None) if action else None
                if recip and content:
                    sent_messages.append({
                        "from": agent_id,
                        "to": recip,
                        "content": content,
                        "step": steps,
                        "timestamp": time.time(),
                    })
            messages.append(ev_data)

        conversation = RemoteConversation(
            agent=agent,
            workspace=workspace,
            max_iteration_per_run=max_iterations,
            callbacks=[event_callback],
            visualizer=None,
        )
        conv_ref[0] = conversation
        conversation.send_message(feature_text)
        deadline = time.time() + float(timeout)
        status = "Error"
        error = None
        for run_attempt in range(4):
            remaining = max(30.0, deadline - time.time())
            try:
                conversation.run(blocking=True, timeout=remaining)
            except Exception as e:
                err_s = str(e)
                if "MaxIterationsReached" in err_s:
                    status = "Submitted"
                    error = None
                    break
                status = "Error"
                error = err_s[:500]
                try:
                    conversation.pause()
                except Exception:
                    pass
                break
            try:
                st_obj = conversation.state
                st_obj._cached_state = None
                _extract_stats_into(st_obj.stats, live_stats)
            except Exception:
                pass
            if has_agent_progress or live_stats["input_tokens"] > 0 or steps > 6:
                status = "Submitted"
                error = None
                break
            # Guard against OpenHands RemoteConversation returning prematurely on initial "idle" status poll.
            if run_attempt < 3 and time.time() + 10.0 < deadline:
                print(
                    f"[{agent_id}] RemoteConversation returned early (steps={steps}, tokens=0); retrying run ({run_attempt + 1}/3)",
                    flush=True,
                )
                time.sleep(2.5)
                continue
            status = "Error"
            error = "RemoteConversation returned prematurely with 0 LLM tokens (idle race)"
            break

        # In Arm 2 serial / serial_matched, make sure agent1's final state is pushed to origin/main even if it forgot to push
        if arm in ("arm2_serial", "arm2_serial_matched") and agent_id == "agent1":
            workspace.execute_command(
                "git add -A && (git diff --cached --quiet || git commit -m 'wip: serial handoff') && git push origin main --force || true",
                cwd="/workspace/repo",
                timeout=30.0,
            )

        git_state = _extract_git_state(workspace, base_commit)

        # Crash/timeout safety net: release lock if agent exited before task done
        if is_local_tanral:
            try:
                workspace.execute_command(
                    "/usr/local/bin/tanral task status --json | grep -qE '\"status\"[[:space:]]*:[[:space:]]*\"(active|waiting|judging)\"' "
                    "&& /usr/local/bin/tanral task done --abandon --note 'agent process ended before task done' || true",
                    cwd="/workspace/repo",
                    timeout=15.0,
                )
            except Exception:
                pass
        elif is_online:
            try:
                workspace.execute_command(
                    "/usr/local/bin/tanral task status --json | grep -qE '\"status\"[[:space:]]*:[[:space:]]*\"(active|waiting|judging)\"' "
                    "&& /usr/local/bin/tanral task done --abandon --note 'agent process ended before task done' || true",
                    cwd="/workspace/repo",
                    timeout=20.0,
                )
                ev_r = workspace.execute_command(
                    "/usr/local/bin/tanral events --after 0 --limit 100 --json",
                    cwd="/workspace/repo",
                    timeout=20.0,
                )
                if ev_r.exit_code == 0 and ev_r.stdout.strip():
                    try:
                        online_events = json.loads(ev_r.stdout)
                    except Exception:
                        online_events = None
            except Exception:
                pass

        try:
            conversation.state._cached_state = None
            _extract_stats_into(conversation.state.stats, live_stats)
        except Exception:
            pass
        total_cost = live_stats["cost"]
        input_tokens = live_stats["input_tokens"]
        output_tokens = live_stats["output_tokens"]
        cache_read_tokens = live_stats["cache_read_tokens"]
        cache_write_tokens = live_stats["cache_write_tokens"]

        if total_cost <= 0 and (input_tokens > 0 or output_tokens > 0):
            # Unified Gemini 3 Flash Platform pricing: $0.50/1M input (cached 10% = $0.05/1M), $3.00/1M output
            non_cached = max(0, input_tokens - cache_read_tokens)
            total_cost = (non_cached * 0.50 + cache_read_tokens * 0.05 + output_tokens * 3.00) / 1_000_000.0

    except Exception as e:
        status = "Error"
        error = str(e)[:500]
    finally:
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True)
        shutil.rmtree(tanral_home_host, ignore_errors=True)

    return {
        "feature_id": feature_id,
        "agent_id": agent_id,
        "status": status,
        "patch": git_state["patch"],
        "head_commit": git_state["head_commit"],
        "tree_hash": git_state["tree_hash"],
        "patch_sha256": git_state["patch_sha256"],
        "cost": round(total_cost, 6),
        "steps": steps,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_tokens": cache_read_tokens,
        "cache_write_tokens": cache_write_tokens,
        "start_ts": round(t0, 3),
        "end_ts": round(time.time(), 3),
        "duration_seconds": round(time.time() - t0, 1),
        "messages": messages,
        "sent_messages": sent_messages,
        "online_events": online_events,
        "error": error,
    }


def _has_retriable_error(res_data: dict[str, Any]) -> bool:
    for a in res_data.get("agents", {}).values():
        if a.get("status") == "Error":
            err = str(a.get("error") or "").lower()
            if int(a.get("steps") or 0) == 0 or "timed out" not in err:
                return True
        elif (
            a.get("status") == "Submitted"
            and int(a.get("steps") or 0) <= 6
            and int(a.get("input_tokens") or 0) == 0
        ):
            return True
    return False


def run_pair(
    item: dict[str, Any],
    *,
    arm: str,
    ablation: str,
    seed: int,
    run_prefix: str,
    out_root: Path,
    model_name: str,
    api_key: str,
    max_iterations: int,
    timeout: int,
    force: bool,
    skip_grade: bool = False,
    grade_only: bool = False,
) -> dict[str, Any]:
    repo = item["repo"]
    task_id = item["task_id"]
    features = sorted(item["features"])
    fstr = "_".join(f"f{f}" for f in features)
    arm_tag = arm if ablation == "none" else f"{arm}__{ablation}"
    log_dir = out_root / run_prefix / arm_tag / f"seed{seed}" / repo / str(task_id) / fstr
    eval_file = log_dir / "eval.json"
    result_file = log_dir / "result.json"

    if grade_only:
        if not result_file.exists():
            raise RuntimeError(f"--grade-only missing result.json at {result_file}")
        prev_res = json.loads(result_file.read_text())
        def _patch_digest_map() -> dict[str, str]:
            out: dict[str, str] = {}
            paths = [log_dir / "solo.patch"] if arm == "arm0_solo" else [
                log_dir / f"agent{features[0]}.patch",
                log_dir / f"agent{features[1]}.patch",
            ]
            for pp in paths:
                out[pp.name] = hashlib.sha256(pp.read_bytes()).hexdigest() if pp.exists() else ""
            return out
        cur_digests = _patch_digest_map()
        if eval_file.exists() and not force:
            prev_eval = json.loads(eval_file.read_text())
            if prev_eval.get("graded_patch_sha256") == cur_digests:
                return {"skipped": True, "item": item, "arm": arm_tag, "seed": seed, "result": prev_res, "eval": prev_eval}
        if arm == "arm0_solo":
            solo_p = log_dir / "solo.patch"
            ev = test_solo(
                repo,
                task_id,
                features[0],
                features[1],
                patch=solo_p,
                timeout=(1800 if "typst" in repo.lower() else 600),
                backend="docker",
                dataset_dir=CB_DATASET,
            )
            if isinstance(ev, dict):
                ev["graded_patch_sha256"] = cur_digests
            eval_file.write_text(json.dumps(ev, indent=2, default=str))
            f1_ok = (ev.get("feature1") or {}).get("passed", False)
            f2_ok = (ev.get("feature2") or {}).get("passed", False)
            both_ok = bool(ev.get("both_passed", False))
            print(
                f"[GRADE {arm_tag:15s}|s{seed}] {repo}:{task_id} {fstr} pass={str(both_ok):5s} "
                f"(f1={int(f1_ok)},f2={int(f2_ok)}) setting=solo",
                flush=True,
            )
            return {"skipped": False, "item": item, "arm": arm_tag, "seed": seed, "result": prev_res, "eval": ev}
        p1 = log_dir / f"agent{features[0]}.patch"
        p2 = log_dir / f"agent{features[1]}.patch"
        grade_p1 = p2 if (arm in ("arm2_serial", "arm2_serial_matched") and p2.exists() and p2.read_text().strip()) else p1
        ev = test_merged(
            repo,
            task_id,
            features[0],
            features[1],
            patch1=grade_p1,
            patch2=p2,
            timeout=(1800 if "typst" in repo.lower() else 600),
            backend="docker",
            dataset_dir=CB_DATASET,
        )
        if isinstance(ev, dict):
            ev["graded_patch_sha256"] = cur_digests
        eval_file.write_text(json.dumps(ev, indent=2, default=str))
        f1_ok = (ev.get("feature1") or {}).get("passed", False)
        f2_ok = (ev.get("feature2") or {}).get("passed", False)
        merge_st = (ev.get("merge") or {}).get("status", "unknown")
        both_ok = bool(ev.get("both_passed", False))
        strict_ok = both_ok and merge_st in ("clean", "identical")
        print(
            f"[GRADE {arm_tag:15s}|s{seed}] {repo}:{task_id} {fstr} pass={str(both_ok):5s} "
            f"strict={str(strict_ok):5s} (f1={int(f1_ok)},f2={int(f2_ok)}) merge={merge_st}",
            flush=True,
        )
        return {"skipped": False, "item": item, "arm": arm_tag, "seed": seed, "result": prev_res, "eval": ev}

    if result_file.exists() and not force:
        prev_res = json.loads(result_file.read_text())
        if not _has_retriable_error(prev_res):
            if skip_grade:
                prev_eval = json.loads(eval_file.read_text()) if eval_file.exists() else {}
                return {"skipped": True, "item": item, "arm": arm_tag, "seed": seed, "result": prev_res, "eval": prev_eval}
            if eval_file.exists():
                prev_eval = json.loads(eval_file.read_text())
                return {"skipped": True, "item": item, "arm": arm_tag, "seed": seed, "result": prev_res, "eval": prev_eval}

    oh_img = _ensure_oh_image(repo, task_id)
    run_id = uuid.uuid4().hex[:8]
    agents = ["solo"] if arm == "arm0_solo" else ["agent1", "agent2"]

    shared_git_host = Path(tempfile.mkdtemp(prefix=f"paper-git-{run_id}-"))
    subprocess.run(["git", "init", "--bare", str(shared_git_host)], check=True, capture_output=True)
    subprocess.run(["chmod", "-R", "777", str(shared_git_host)], check=True)

    tanral_pid = None
    tanral_tokens: dict[str, str] = {}
    online_handoffs: dict[str, str] = {}
    online_boot_file: Path | None = None
    if arm == "arm3_online256":
        tanral_pid, online_handoffs, online_boot_file = _create_online256_project(
            name=f"exp-{run_prefix}-{repo[:18]}-{task_id}-{fstr}-s{seed}-{run_id}"
        )
    elif arm in LOCAL_TANRAL_ARMS:
        tanral_pid, tanral_tokens = _create_local_tanral_project(
            name=f"{run_prefix}-{arm_tag}-s{seed}-{repo}-{task_id}-{fstr}-{run_id}",
            accept_mode=LOCAL_TANRAL_ARMS[arm],
            ablation=ablation,
        )

    t0 = time.time()
    started_at = datetime.now().isoformat()
    results: dict[str, dict[str, Any]] = {}
    serial_b_launch_ts: float | None = None

    def run_agent(
        aid: str,
        fid: int,
        barrier=None,
        serial_init_ev=None,
        custom_task_text: str | None = None,
        peer_requirement: str | None = None,
    ) -> None:
        results[aid] = _run_one_agent(
            arm=arm,
            ablation=ablation,
            repo=repo,
            task_id=task_id,
            feature_id=fid,
            agent_id=aid,
            agents=agents,
            oh_img=oh_img,
            run_id=run_id,
            seed=seed,
            shared_git_host=shared_git_host,
            model_name=model_name,
            api_key=api_key,
            max_iterations=max_iterations,
            timeout=timeout,
            tanral_pid=tanral_pid,
            tanral_token=tanral_tokens.get(aid),
            online_handoff=online_handoffs.get(aid),
            online_boot_file=online_boot_file,
            init_barrier=barrier,
            serial_init_done=serial_init_ev,
            custom_task_text=custom_task_text,
            peer_requirement=peer_requirement,
        )

    try:
        if arm == "arm0_solo":
            combined = []
            for fid in features:
                ftxt = (CB_DATASET / repo / f"task{task_id}" / f"feature{fid}" / "feature.md").read_text()
                combined.append(f"## Feature {fid}\n\n{ftxt}")
            solo_task_text = "\n\n---\n\n".join(combined)
            run_agent("solo", features[0], custom_task_text=solo_task_text)
        elif arm == "arm2_serial":
            # Strictly serial: A runs completely first, then B runs on top of A's HEAD
            run_agent("agent1", features[0])
            serial_b_launch_ts = round(time.time(), 3)
            run_agent("agent2", features[1])
        elif arm == "arm2_serial_matched":
            # Prompt + requirement-sharing matched serial control:
            # A runs first with matched instructions; B runs on top of A's HEAD with A's full requirement text + matched instructions
            f1_text = (CB_DATASET / repo / f"task{task_id}" / f"feature{features[0]}" / "feature.md").read_text()
            run_agent("agent1", features[0])
            serial_b_launch_ts = round(time.time(), 3)
            run_agent("agent2", features[1], peer_requirement=f1_text)
        elif arm == "arm4_serial_accept":
            # Serial black-box acceptance: A runs alone until `serial_accept_requested` (or exits),
            # THEN B launches on clean base c0 (blind to A's code) to write black-box tests for A.
            init_ev = threading.Event()
            th_a = threading.Thread(target=run_agent, args=("agent1", features[0], None, init_ev))
            th_a.start()
            # Wait for A to either trigger serial_accept_requested or finish
            while th_a.is_alive():
                if init_ev.is_set() and tanral_pid:
                    snap = _get_local_snapshot(tanral_pid)
                    if snap:
                        evs = snap.get("events", [])
                        if any(e.get("kind") in ("serial_accept_requested", "done", "abandoned") for e in evs):
                            break
                time.sleep(0.5)
            serial_b_launch_ts = round(time.time(), 3)
            th_b = threading.Thread(target=run_agent, args=("agent2", features[1], None, None))
            th_b.start()
            th_a.join()
            th_b.join()
        else:
            # Physically concurrent arms (arm1_baseline, arm3_online256, arm3_local_default, arm5a_accept_w1, arm5b_accept_bidir)
            barrier = threading.Barrier(2)
            threads = [
                threading.Thread(target=run_agent, args=(aid, fid, barrier, None))
                for aid, fid in zip(agents, features)
            ]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
    finally:
        shutil.rmtree(shared_git_host, ignore_errors=True)

    duration = round(time.time() - t0, 1)
    log_dir.mkdir(parents=True, exist_ok=True)

    sent_all = []
    online_events = None
    for aid in agents:
        r = results[aid]
        fid = r["feature_id"]
        patch_name = "solo.patch" if arm == "arm0_solo" else f"agent{fid}.patch"
        traj_name = "solo_traj.json" if arm == "arm0_solo" else f"agent{fid}_traj.json"
        (log_dir / patch_name).write_text(r.get("patch", ""))
        (log_dir / traj_name).write_text(
            json.dumps(
                {
                    "repo": repo,
                    "task_id": task_id,
                    "feature_id": fid,
                    "features": features if arm == "arm0_solo" else [fid],
                    "agent_id": aid,
                    "model": model_name,
                    "seed": seed,
                    "status": r.get("status"),
                    "cost": r.get("cost"),
                    "steps": r.get("steps"),
                    "messages": r.get("messages", []),
                },
                indent=2,
                default=str,
            )
        )
        sent_all.extend(r.get("sent_messages", []))
        if r.get("online_events") is not None:
            cand = r["online_events"]
            prev_n = len(online_events.get("events", [])) if isinstance(online_events, dict) else 0
            cand_n = len(cand.get("events", [])) if isinstance(cand, dict) else 0
            if online_events is None or cand_n >= prev_n:
                online_events = cand
    sent_all.sort(key=lambda m: float(m.get("timestamp", 0)))
    (log_dir / "conversation.json").write_text(json.dumps(sent_all, indent=2, default=str))

    # Dump Tanral server event timeline for C2 analysis
    if arm in LOCAL_TANRAL_ARMS and tanral_pid:
        snap = _get_local_snapshot(tanral_pid)
        if snap is not None:
            (log_dir / "tanral_snapshot.json").write_text(json.dumps(snap, indent=2, default=str))
    elif arm == "arm3_online256" and online_events is not None:
        (log_dir / "tanral_events.json").write_text(json.dumps(online_events, indent=2, default=str))

    if arm == "arm0_solo":
        r_solo = results["solo"]
        total_cost = round(r_solo.get("cost", 0.0), 6)
        total_steps = r_solo.get("steps", 0)
        patch_identical = True
        tree_identical = True
        head_identical = True
        err_summary = r_solo["error"]
    else:
        r1, r2 = results["agent1"], results["agent2"]
        total_cost = round(r1.get("cost", 0.0) + r2.get("cost", 0.0), 6)
        total_steps = r1.get("steps", 0) + r2.get("steps", 0)
        patch_identical = bool(r1["patch"]) and (r1["patch"] == r2["patch"])
        tree_identical = bool(r1["tree_hash"]) and (r1["tree_hash"] == r2["tree_hash"])
        head_identical = bool(r1["head_commit"]) and (r1["head_commit"] == r2["head_commit"])
        err_summary = r1["error"] or r2["error"]

    result_data = {
        "pair_id": item.get("id", f"{repo}:task{task_id}:{fstr}"),
        "repo": repo,
        "task_id": task_id,
        "features": features,
        "conflict": item.get("conflict"),
        "source": item.get("source"),
        "arm": arm,
        "ablation": ablation,
        "seed": seed,
        "run_id": run_id,
        "run_prefix": run_prefix,
        "model": model_name,
        "started_at": started_at,
        "ended_at": datetime.now().isoformat(),
        "pair_start_ts": round(t0, 3),
        "pair_end_ts": round(time.time(), 3),
        "serial_b_launch_ts": serial_b_launch_ts,
        "duration_seconds": duration,
        "patch_identical": patch_identical,
        "tree_identical": tree_identical,
        "head_identical": head_identical,
        "total_cost": total_cost,
        "total_steps": total_steps,
        "messages_sent": len(sent_all),
        "tanral_project_id": tanral_pid,
        "agents": {
            aid: {
                "feature_id": results[aid]["feature_id"],
                "status": results[aid]["status"],
                "cost": results[aid]["cost"],
                "steps": results[aid]["steps"],
                "input_tokens": results[aid]["input_tokens"],
                "output_tokens": results[aid]["output_tokens"],
                "cache_read_tokens": results[aid]["cache_read_tokens"],
                "cache_write_tokens": results[aid]["cache_write_tokens"],
                "start_ts": results[aid]["start_ts"],
                "end_ts": results[aid]["end_ts"],
                "duration_seconds": results[aid]["duration_seconds"],
                "head_commit": results[aid]["head_commit"],
                "tree_hash": results[aid]["tree_hash"],
                "patch_sha256": results[aid]["patch_sha256"],
                "patch_lines": len(results[aid]["patch"].splitlines()),
                "error": results[aid]["error"],
            }
            for aid in agents
        },
    }
    result_file.write_text(json.dumps(result_data, indent=2))

    # Official unmodified CooperBench v0.0.19 Docker grading (unless --skip-grade for pipelined scheduling)
    if skip_grade:
        print(
            f"[RUN   {arm_tag:15s}|s{seed}] {repo}:{task_id} {fstr} conflict={str(item.get('conflict')):5s} "
            f"p/t/h={int(patch_identical)}/{int(tree_identical)}/{int(head_identical)} "
            f"steps={total_steps:3d} cost=${total_cost:.3f} time={duration:4.0f}s "
            f"err={err_summary} (skip-grade)",
            flush=True,
        )
        return {"skipped": False, "skip_grade": True, "item": item, "arm": arm_tag, "seed": seed, "result": result_data, "eval": {}}

    if arm == "arm0_solo":
        solo_p = log_dir / "solo.patch"
        ev = test_solo(
            repo,
            task_id,
            features[0],
            features[1],
            patch=solo_p,
            timeout=(1800 if "typst" in repo.lower() else 600),
            backend="docker",
            dataset_dir=CB_DATASET,
        )
        eval_file.write_text(json.dumps(ev, indent=2, default=str))
        f1_ok = (ev.get("feature1") or {}).get("passed", False)
        f2_ok = (ev.get("feature2") or {}).get("passed", False)
        both_ok = bool(ev.get("both_passed", False))
        print(
            f"[{arm_tag:18s}|s{seed}] {repo}:{task_id} {fstr} conflict={str(item.get('conflict')):5s} "
            f"pass={str(both_ok):5s} (f1={int(f1_ok)},f2={int(f2_ok)}) setting=solo "
            f"steps={total_steps:3d} cost=${total_cost:.3f} time={duration:4.0f}s err={err_summary}",
            flush=True,
        )
        return {"skipped": False, "item": item, "arm": arm_tag, "seed": seed, "result": result_data, "eval": ev}

    p1 = log_dir / f"agent{features[0]}.patch"
    p2 = log_dir / f"agent{features[1]}.patch"
    # For Arm 2 (strict serial handoff A -> B), Agent 2 built on top of Agent 1's committed HEAD_1
    # so Agent 2's patch IS the single integrated final state HEAD_2 (merging HEAD_1 into HEAD_2
    # would self-conflict). Keep raw agent{f1}.patch on disk for audit, and grade final HEAD_2.
    grade_p1 = p2 if (arm in ("arm2_serial", "arm2_serial_matched") and p2.exists() and p2.read_text().strip()) else p1
    ev = test_merged(
        repo,
        task_id,
        features[0],
        features[1],
        patch1=grade_p1,
        patch2=p2,
        timeout=(1800 if "typst" in repo.lower() else 600),
        backend="docker",
        dataset_dir=CB_DATASET,
    )
    eval_file.write_text(json.dumps(ev, indent=2, default=str))

    f1_ok = (ev.get("feature1") or {}).get("passed", False)
    f2_ok = (ev.get("feature2") or {}).get("passed", False)
    merge_st = (ev.get("merge") or {}).get("status", "unknown")
    both_ok = bool(ev.get("both_passed", False))
    strict_ok = both_ok and merge_st in ("clean", "identical")
    print(
        f"[{arm_tag:18s}|s{seed}] {repo}:{task_id} {fstr} conflict={str(item.get('conflict')):5s} "
        f"pass={str(both_ok):5s} strict={str(strict_ok):5s} (f1={int(f1_ok)},f2={int(f2_ok)}) "
        f"merge={merge_st:10s} p/t/h={int(patch_identical)}/{int(tree_identical)}/{int(head_identical)} "
        f"steps={total_steps:3d} cost=${total_cost:.3f} time={duration:4.0f}s "
        f"err={err_summary}",
        flush=True,
    )
    return {"skipped": False, "item": item, "arm": arm_tag, "seed": seed, "result": result_data, "eval": ev}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(EXP_DIR / "manifests" / "manifest_smoke2.json"))
    ap.add_argument("--arms", default="arm1_baseline,arm2_serial,arm3_online256,arm4_serial_accept,arm5a_accept_w1,arm5b_accept_bidir")
    ap.add_argument("--ablation", choices=["none", "no_ambiguity", "no_regression", "no_semantic", "fail_closed"], default="none")
    ap.add_argument("--seeds", default="1")
    ap.add_argument("--run-prefix", default="smoke2")
    ap.add_argument("--key-file", default=str(DEFAULT_KEY_FILE))
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--max-iterations", type=int, default=100)
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--only-pair", default=None, help="Run/grade only matching item['id']")
    ap.add_argument("--skip-grade", action="store_true", help="Skip Docker grading so scheduler can pipeline it")
    ap.add_argument("--grade-only", action="store_true", help="Only run official Docker grading on existing patches")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if args.skip_grade and args.grade_only:
        raise SystemExit("Cannot pass both --skip-grade and --grade-only")

    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    for a in arms:
        if a not in ALL_ARMS:
            raise SystemExit(f"Unknown arm {a!r}; choices: {ALL_ARMS}")
    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    api_key = "" if args.grade_only else Path(args.key_file).read_text().strip()
    items = json.loads(Path(args.manifest).read_text())
    if args.only_pair:
        items = [it for it in items if it.get("id") == args.only_pair]
        if not items:
            raise SystemExit(f"--only-pair {args.only_pair!r} not found in {args.manifest}")
    out_root = EXP_DIR / "runs"
    out_root.mkdir(parents=True, exist_ok=True)

    print(
        f"=== Tanral Paper C1 Runner | prefix={args.run_prefix} | pairs={len(items)} | "
        f"arms={arms} | ablation={args.ablation} | seeds={seeds} | model={args.model} | timeout={args.timeout}s "
        f"| skip_grade={args.skip_grade} grade_only={args.grade_only} ===",
        flush=True,
    )

    all_rows = []
    # Run seed-by-seed, pair-by-pair across arms so partial checkpoints are balanced across all arms!
    for seed in seeds:
        for idx, item in enumerate(items, 1):
            print(f"\n--- Seed {seed} | Pair {idx}/{len(items)}: {item['id']} (conflict={item.get('conflict')}) ---", flush=True)
            for arm in arms:
                row = run_pair(
                    item,
                    arm=arm,
                    ablation=args.ablation,
                    seed=seed,
                    run_prefix=args.run_prefix,
                    out_root=out_root,
                    model_name=args.model,
                    api_key=api_key,
                    max_iterations=args.max_iterations,
                    timeout=args.timeout,
                    force=args.force,
                    skip_grade=args.skip_grade,
                    grade_only=args.grade_only,
                )
                all_rows.append(row)

    if args.only_pair or args.skip_grade:
        return

    # Compact summary per arm
    print("\n=== AGGREGATE SUMMARY ===", flush=True)
    agg: dict[str, Any] = {}
    for arm in arms:
        arm_tag = arm if args.ablation == "none" else f"{arm}__{args.ablation}"
        rows = [r for r in all_rows if r["arm"] == arm_tag]
        n = len(rows)
        passed = sum(1 for r in rows if (r.get("eval") or {}).get("both_passed"))
        strict = sum(1 for r in rows if (r.get("eval") or {}).get("both_passed") and ((r.get("eval") or {}).get("merge") or {}).get("status") in ("clean", "identical"))
        c_rows = [r for r in rows if r["item"].get("conflict") is True]
        nc_rows = [r for r in rows if r["item"].get("conflict") is False]
        c_pass = sum(1 for r in c_rows if (r.get("eval") or {}).get("both_passed"))
        nc_pass = sum(1 for r in nc_rows if (r.get("eval") or {}).get("both_passed"))
        p_id = sum(1 for r in rows if r["result"].get("patch_identical"))
        t_id = sum(1 for r in rows if r["result"].get("tree_identical"))
        h_id = sum(1 for r in rows if r["result"].get("head_identical"))
        cost = sum(r["result"].get("total_cost", 0.0) for r in rows)
        med_dur = sorted(r["result"].get("duration_seconds", 0.0) for r in rows)[n // 2] if n else 0.0
        agg[arm_tag] = {
            "runs": n,
            "official_pass": passed,
            "official_pass_pct": round(100.0 * passed / n, 2) if n else 0.0,
            "strict_pass": strict,
            "strict_pass_pct": round(100.0 * strict / n, 2) if n else 0.0,
            "conflict_pass": f"{c_pass}/{len(c_rows)}",
            "nonconflict_pass": f"{nc_pass}/{len(nc_rows)}",
            "patch_identical": f"{p_id}/{n}",
            "tree_identical": f"{t_id}/{n}",
            "head_identical": f"{h_id}/{n}",
            "median_wall_s": med_dur,
            "total_cost_usd": round(cost, 4),
        }
        print(
            f"  {arm_tag:20s}: pass={passed}/{n} ({agg[arm_tag]['official_pass_pct']:5.1f}%) "
            f"strict={strict}/{n} | conflict={c_pass}/{len(c_rows)} nonconflict={nc_pass}/{len(nc_rows)} | "
            f"p/t/h={p_id}/{t_id}/{h_id} | med_t={med_dur:4.0f}s | cost=${cost:.3f}",
            flush=True,
        )

    summary_path = out_root / args.run_prefix / "summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps({
        "run_prefix": args.run_prefix,
        "manifest": args.manifest,
        "arms": arms,
        "ablation": args.ablation,
        "seeds": seeds,
        "model": args.model,
        "aggregate": agg,
    }, indent=2) + "\n")
    print(f"\nSaved summary -> {summary_path}", flush=True)


if __name__ == "__main__":
    main()
