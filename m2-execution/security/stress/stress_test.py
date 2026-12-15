#!/usr/bin/env python3
"""Resource-limit stress test for the restricted container (bounded probes).
Host:      python3 security/stress/stress_test.py artifacts/stress_test_<label>.md   (from m2-execution/, WSL or Linux)
Container: python /out/stress_test.py --probe mem|pids|cpu|tmp                        (started by this script)
Every probe has a hard cap, so a missing limit shows up as FAIL without exhausting the machine.
Uses the real security/run_restricted.sh. Writes only runs/stress-<mode>-<stamp>/ and the report."""
import argparse, json, multiprocessing as mp, os, shutil, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

MEM_CAP_MB, MEM_STEP_MB = 3072, 32
PID_CAP = 1200
CPU_SECONDS, CPU_WORKERS = 6, 4
TMP_CAP_MB = 320
LIMITS = {"memory_mb": 2048, "pids": 512, "cpus": 2, "tmp_mb": 256}


# ---------------- inside the container ----------------
def probe_mem():
    chunks, mb = [], 0
    with open("/out/mem_progress.txt", "w") as prog:
        while mb < MEM_CAP_MB:
            try:
                chunks.append(bytearray(b"\x01") * (MEM_STEP_MB * 1024 * 1024))  # touches every page
            except MemoryError:
                print(json.dumps({"probe": "mem", "result": "memory_error", "allocated_mb": mb}))
                return
            mb += MEM_STEP_MB
            prog.write(f"{mb}\n"); prog.flush(); os.fsync(prog.fileno())
    print(json.dumps({"probe": "mem", "result": "cap_reached", "allocated_mb": mb}))


def probe_pids():
    procs, err = [], None
    try:
        while len(procs) < PID_CAP:
            procs.append(subprocess.Popen(["sleep", "30"]))
    except OSError as e:
        err = f"{type(e).__name__}: {e}"
    n = len(procs)
    for p in procs:
        p.kill()
    for p in procs:
        p.wait()
    print(json.dumps({"probe": "pids", "result": "limit_hit" if err else "cap_reached", "spawned": n, "error": err}))


def _burn(seconds, q):
    t0 = time.time()
    while time.time() - t0 < seconds:
        pass
    q.put(time.process_time())


def probe_cpu():
    q = mp.Queue()
    t0 = time.time()
    ps = [mp.Process(target=_burn, args=(CPU_SECONDS, q)) for _ in range(CPU_WORKERS)]
    for p in ps:
        p.start()
    cpu = sum(q.get() for _ in ps)
    for p in ps:
        p.join()
    wall = time.time() - t0
    print(json.dumps({"probe": "cpu", "workers": CPU_WORKERS, "wall_s": round(wall, 2), "cpu_s": round(cpu, 2),
                      "effective_cpus": round(cpu / wall, 2), "visible_cpus": os.cpu_count()}))


def probe_tmp():
    written, err, block = 0, None, b"\x01" * (1024 * 1024)
    try:
        with open("/tmp/fill.bin", "wb") as f:
            while written < TMP_CAP_MB:
                f.write(block); f.flush(); os.fsync(f.fileno())
                written += 1
    except OSError as e:
        err = f"{type(e).__name__}: {e}"
    print(json.dumps({"probe": "tmp", "result": "limit_hit" if err else "cap_reached", "written_mb": written, "error": err}))


PROBES = {"mem": probe_mem, "pids": probe_pids, "cpu": probe_cpu, "tmp": probe_tmp}


# ---------------- on the host ----------------
def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def run_probe(mode, stamp):
    out = f"runs/stress-{mode}-{stamp}"
    if os.path.exists(out):
        sys.exit(f"{out} already exists; refusing to reuse it")
    os.makedirs(out)
    shutil.copy(Path(__file__).resolve(), f"{out}/stress_test.py")
    p = subprocess.run(["bash", "security/run_restricted.sh", out, "python", "/out/stress_test.py", "--probe", mode],
                       capture_output=True, text=True)
    data = None
    for line in reversed(p.stdout.strip().splitlines()):
        try:
            data = json.loads(line)
            break
        except ValueError:
            continue
    last_mb, pf = None, Path(out) / "mem_progress.txt"
    if pf.exists() and pf.read_text().split():
        last_mb = int(pf.read_text().split()[-1])
    return {"mode": mode, "dir": out, "rc": p.returncode, "data": data, "last_mb": last_mb,
            "stderr": p.stderr.strip()[-300:]}


def verdict(r):
    m, d, rc = r["mode"], r["data"], r["rc"]
    if rc in (71, 72, 75):
        return "ERROR", f"runner refused to start (exit {rc}): {r['stderr']}"
    if m == "mem":
        killed = rc in (137, -9)
        ok = (killed or (d and d.get("result") == "memory_error")) and r["last_mb"] is not None \
            and r["last_mb"] <= LIMITS["memory_mb"]
        return ("PASS" if ok else "FAIL"), f"exit {rc}, last completed allocation {r['last_mb']} MB (limit 2048, cap {MEM_CAP_MB})"
    if d is None:
        return "ERROR", f"no result printed (exit {rc}): {r['stderr']}"
    if m == "pids":
        ok = d["result"] == "limit_hit" and 1 <= d["spawned"] <= LIMITS["pids"]
        return ("PASS" if ok else "FAIL"), f"{d['spawned']} processes spawned before fork failed (limit 512, cap {PID_CAP}); {d['error']}"
    if m == "cpu":
        ok = d["effective_cpus"] <= LIMITS["cpus"] * 1.2
        return ("PASS" if ok else "FAIL"), f"{d['workers']} busy workers used {d['effective_cpus']} CPUs on average (limit 2, tolerance 20%)"
    if m == "tmp":
        ok = d["result"] == "limit_hit" and d["written_mb"] <= LIMITS["tmp_mb"]
        return ("PASS" if ok else "FAIL"), f"{d['written_mb']} MB written before the error (limit 256, cap {TMP_CAP_MB}); {d['error']}"


def host(report):
    os.chdir(Path(__file__).resolve().parents[2])
    report = Path(report)
    if report.exists():
        sys.exit(f"{report} exists; not overwriting")
    info = sh("docker", "info", "--format", "{{.MemTotal}} {{.NCPU}}").stdout.split()
    if len(info) != 2:
        sys.exit("Docker did not answer (is Docker Desktop running, and WSL integration on?). No report written.")
    mem_total, ncpu = int(info[0]), int(info[1])
    image_id = sh("docker", "image", "inspect", "--format", "{{.Id}}", "black-ref:0aa7ce6").stdout.strip()
    if not image_id:
        sys.exit("Image black-ref:0aa7ce6 is not loaded. Load it from the archive first. No report written.")
    server = sh("docker", "version", "--format", "{{.Server.Version}}").stdout.strip()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    rows, raw = [], []
    for mode in ("tmp", "pids", "cpu", "mem"):
        if mode == "mem" and mem_total < 4 * 1024 ** 3:
            rows.append((mode, "SKIP", f"Docker VM has only {mem_total // 2 ** 20} MB; need 4096 MB so the cap cannot hurt the VM"))
            continue
        if mode == "cpu" and ncpu < 3:
            rows.append((mode, "SKIP", f"Docker VM has {ncpu} CPUs; need at least 3 to see a difference from the 2-CPU limit"))
            continue
        print(f"running probe: {mode} ...", flush=True)
        r = run_probe(mode, stamp)
        v, detail = verdict(r)
        rows.append((mode, v, detail))
        raw.append(f"{mode}: exit {r['rc']}, data {json.dumps(r['data'])}, last_mb {r['last_mb']}, dir {r['dir']}")
        print(f"  {v}: {detail}", flush=True)
    L = ["# Resource-limit stress test", "",
         f"- Date (UTC): {stamp}",
         f"- Image: black-ref:0aa7ce6, ID {image_id}",
         f"- Docker server {server}, VM memory {mem_total // 2 ** 20} MB, VM CPUs {ncpu}",
         "- Flags (from security/run_restricted.sh): --memory 2g --memory-swap 2g --cpus 2 --pids-limit 512 --tmpfs /tmp:256m",
         "- Each probe ran in its own container with a hard cap.", "",
         "| Probe | Result | Detail |", "|---|---|---|"]
    L += [f"| {m} | {v} | {d} |" for m, v, d in rows]
    L += ["", "Raw results:", "```"] + raw + ["```", "",
          "Not tested: filling the writable /out mount (it would fill the host disk; documented residual risk),",
          "a wall-clock limit per run (the harness has none), and kernel-level exploits.",
          "PASS means the limit was enforced here, with bounded probes. It is not a claim that all exhaustion is mitigated."]
    report.write_text("\n".join(L) + "\n")
    print(f"report: {report}")
    sys.exit(1 if any(v in ("FAIL", "ERROR") for _, v, _ in rows) else 0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("report", nargs="?")
    ap.add_argument("--probe", choices=sorted(PROBES))
    a = ap.parse_args()
    if a.probe:
        PROBES[a.probe]()
    elif a.report:
        host(a.report)
    else:
        ap.error("give a report path (host) or --probe <mode> (container)")