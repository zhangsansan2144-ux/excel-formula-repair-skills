"""Local, input-only task staging and independent SpreadsheetBench scoring.

No inference API is implemented here. A model client can call the bounded tool
interface; deterministic controls test the plumbing without pretending to be agents.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
LOCAL = PROJECT / "local-validation"
UPSTREAM = LOCAL / "upstream"
ARCHIVE = LOCAL / "downloads/verified.zip"
RUNTIME = Path("<LOCAL_RUNTIME>")
PYTHON = RUNTIME / "python/bin/python3"
SOFFICE = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
EXPECTED_VERSION = "LibreOffice 26.8.3.1"
BUDGET = {"max_tool_calls": 40, "wall_seconds": 1200, "command_seconds": 60, "max_result_chars": 12000}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for b in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".checkpoint-", delete=False) as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
        temporary = stream.name
    os.replace(temporary, path)


def split():
    path = ROOT / "split-v1.json"
    expected = (ROOT / "split-v1.sha256").read_text().split()[0]
    if sha(path) != expected:
        raise ValueError("Frozen split checksum changed")
    return read(path)


def row_for(task_id):
    with zipfile.ZipFile(ARCHIVE) as z:
        rows = json.loads(z.read("spreadsheetbench-v2-verified/Debugging/dataset.json"))
    return next(r for r in rows if r["id"] == task_id)


def extract(rel, destination):
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ARCHIVE) as z:
        dest.write_bytes(z.read("spreadsheetbench-v2-verified/Debugging/" + rel))


def version():
    p = subprocess.run([str(SOFFICE), "--version"], capture_output=True, text=True, timeout=20)
    if p.returncode or not p.stdout.startswith(EXPECTED_VERSION + " "):
        raise RuntimeError("Expected installed LibreOffice 26.8.3.1; stop instead of silently switching engines")
    return p.stdout.strip()


def env_for(cache):
    env = os.environ.copy()
    # Do not let inherited overrides silently change the official numerical checks.
    for k in list(env):
        if k.startswith("SSB_"):
            env.pop(k)
    env.update({"SSB_ALLOW_HOST_LO": "1", "SSB_RECALC_DIR": str(cache),
                "PYTHONPATH": str(LOCAL / "python-deps"),
                "PATH": str(PYTHON.parent) + os.pathsep + str(SOFFICE.parent) + os.pathsep + "/usr/bin:/bin"})
    return env


def trusted(name, command, cwd, cache, timeout=180):
    """Only developer-authored fixed commands, never model-provided shell text."""
    cwd = Path(cwd)
    cwd.mkdir(parents=True, exist_ok=True)
    p = subprocess.run([str(x) for x in command], cwd=cwd, env=env_for(cache),
                       capture_output=True, text=True, timeout=timeout)
    (cwd / (name + ".log")).write_text(p.stdout + "\nSTDERR:\n" + p.stderr)
    if p.returncode:
        raise RuntimeError(f"Infrastructure error in {name}; see controller log (not a task failure)")
    return p.stdout.strip()


def state_path(trial):
    if not re.fullmatch(r"[0-9a-f]{16}", trial):
        raise ValueError("Invalid opaque trial ID")
    return ROOT / "controller/trials" / trial / "state.json"


def load_state(trial):
    return read(state_path(trial))


def workspace(trial):
    state_path(trial)  # Validate before constructing any model-facing path.
    return ROOT / "workspaces" / trial


def safe_workspace_target(trial, relative):
    """Never let a model-created symlink redirect a trusted writer."""
    ws = workspace(trial).resolve()
    target = ws / relative
    if target.is_symlink() or target.parent.resolve() != ws:
        raise ValueError("Trusted output destination must be a direct workspace file")
    if target.exists() and (not target.is_file() or target.stat().st_nlink != 1):
        raise ValueError("Trusted output destination must not be a link or directory")
    return target


def profile_for(trial):
    """Default-deny Seatbelt profile for model-generated Python processes."""
    ws = workspace(trial).resolve()
    readonly = ["/System", "/usr", "/bin", "/sbin", "/Library/Apple", "/private/var/db/dyld",
                str((RUNTIME / "python").resolve()), str(ws)]
    lines = ["(version 1)", "(deny default)", "(allow process*)", "(allow sysctl-read)",
             "(allow mach-lookup)", "(allow file-read-metadata)"]
    lines += [f"(allow file-read* file-map-executable (subpath {json.dumps(p)}))" for p in readonly]
    # Darwin's loader opens the root directory itself. `literal` is exact;
    # unlike `subpath`, this never permits reading descendants of root.
    lines += ["(allow file-read-data (literal \"/\"))",
              "(allow file-read-data (literal \"/private/etc/apache2/mime.types\"))",
              "(allow file-read* file-write* (literal \"/dev/null\"))",
              "(allow file-read* (literal \"/dev/urandom\") (literal \"/dev/random\"))",
              f"(allow file-write* (subpath {json.dumps(str(ws))}))",
              f"(deny file-write* (literal {json.dumps(str(ws / 'input.xlsx'))}))",
              f"(deny file-write* (literal {json.dumps(str(ws / 'TASK.md'))}))",
              f"(deny file-write* (subpath {json.dumps(str(ws / 'skill'))}))"]
    # Defense in depth, also making the data/credential exclusions explicit.
    for private in [ROOT / "controller", LOCAL, Path.home() / ".codex",
                    Path.home() / ".aws", Path.home() / ".ssh", Path.home() / "Library/Keychains"]:
        lines.append(f"(deny file-read-data (subpath {json.dumps(str(private))}))")
    return "\n".join(lines)


def prepare(task_id, arm="bare", skill=None, purpose="formal", attempt=1, budget=None, input_from=None):
    limits = dict(BUDGET if budget is None else budget)
    if set(limits) != set(BUDGET) or any(not isinstance(v, (int, float)) or v <= 0 for v in limits.values()):
        raise ValueError("Expected all positive budget limits")
    manifest = split()
    entry = next(t for t in manifest["tasks"] if t["id"] == task_id)
    if entry["split"] != "test":
        raise ValueError("Formal preparation requires a held-out task")
    from efficient_study import authorize_task
    authorize_task(task_id, arm, skill, limits)
    if arm not in ("bare", "v1", "v2"):
        raise ValueError("Unknown arm")
    if purpose != "formal":
        raise ValueError("This runner only prepares frozen formal tasks")
    if arm == "bare" and skill:
        raise ValueError("Bare arm must not load a custom Skill")
    if arm != "bare" and (not skill or not (Path(skill) / "SKILL.md").is_file()):
        raise ValueError("A real versioned SKILL.md is required; placeholders are not experimental conditions")
    if sha(ARCHIVE) != manifest["dataset_sha256"]:
        raise ValueError("Dataset archive checksum mismatch")
    engine = version()
    trial = uuid.uuid4().hex[:16]
    control = state_path(trial).parent
    ws = workspace(trial)
    control.mkdir(parents=True)
    ws.mkdir(parents=True)
    (ws / "tmp").mkdir()
    row = row_for(task_id)
    src = control / "input-source/input_output.xlsx"
    extract(row["spreadsheet_path"], src)
    # Input-only recalculation: never extract a reference during prepare.
    target = ws / "input.xlsx"
    if input_from:
        previous = load_state(input_from)
        donor = workspace(input_from) / "input.xlsx"
        if previous["task_id"] != task_id or previous["engine"] != engine or sha(donor) != previous["input_sha256"]:
            raise ValueError("Paired input does not match task, engine or sealed hash")
        shutil.copy2(donor, target)
    else:
        out = trusted("prepare-input", [PYTHON, UPSTREAM / "evaluation/recalc.py", "--mode", "outputs",
                                       "--path", src.parent, "--engine", "libreoffice"], control, control / "cache")
        computed = Path(out.splitlines()[-1]) / src.name
        shutil.copy2(computed, target)
        sys.path[:0] = [str(UPSTREAM / "evaluation"), str(UPSTREAM / "harbor")]
        import datatables
        import sanitize_input
        from unused_strings import blank_unused
        datatables.reattach(str(src), str(target))
        blank_unused(str(target))
        sanitize_input.sanitize(target, "Debugging")
    skill_hashes = {}
    if skill:
        folder = Path(skill).resolve()
        if any(p.is_symlink() for p in folder.rglob("*")):
            raise ValueError("Skill package must not contain symlinks")
        shutil.copytree(folder, ws / "skill", ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        skill_hashes = {str(p.relative_to(ws)): sha(p) for p in (ws / "skill").rglob("*") if p.is_file()}
    prompt = (row["instruction"] + "\n\nInput: input.xlsx\nSave the completed workbook as output.xlsx.\n"
              "Work within this task directory. The reference answer and scoring criteria are not available.\n"
              "Keep a record of changes and checks. Submit once; scoring feedback is only produced after submission.\n"
              "Available common tools: bounded Python execution, workbook recalculation, submit.\n"
              "Batch related inspections and print compact relevant ranges; avoid full-workbook dumps. Reserve requests for writing, recalculation, checking and submission.\n"
              f"Limits: {limits['max_tool_calls']} tool requests and {limits['wall_seconds']} seconds for the model run, including tools. Submit before either limit; submission consumes one request.\n")
    if arm != "bare":
        prompt += "Read and use skill/SKILL.md for this task.\n"
    (ws / "TASK.md").write_text(prompt)
    state = {"trial": trial, "task_id": task_id, "split": entry["split"], "arm": arm, "purpose": purpose,
             "attempt": attempt, "status": "prepared", "engine": engine, "budget": limits, "paired_input_from": input_from,
             "input_sha256": sha(target), "prompt_sha256": sha(ws / "TASK.md"), "skill_sha256": skill_hashes,
             "source_input_sha256": sha(src), "tool_calls": 0, "started_at": None,
             "model": None, "input_tokens": None, "output_tokens": None, "model_run_verified": False,
             "standard_answer_extracted_at_prepare": False, "created_at": time.time()}
    write(state_path(trial), state)
    (control / "tool-sandbox.sb").write_text(profile_for(trial))
    return {"trial": trial, "workspace": str(ws), "status": "prepared", "model_run_verified": False}


def validate_output(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Output must be a regular standalone file, not a link")
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("Output exceeds the engineering file-size limit")
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 512 * 1024 * 1024:
            raise ValueError("Expanded workbook is too large")
        if "xl/workbook.xml" not in z.namelist():
            raise ValueError("Not an XLSX workbook")
        # The trusted native recalc must not be used to open extra files/URLs.
        if any("externallinks/" in n.lower() or "vbaproject" in n.lower() or n.lower().endswith("connections.xml") for n in z.namelist()):
            raise ValueError("External connections/macros are outside this runner's supported scope")
        for n in z.namelist():
            if n.startswith("xl/worksheets/") and n.endswith(".xml"):
                data = z.read(n)
                for formula in re.findall(rb"<f\b[^>]*>(.*?)</f>", data, re.S):
                    if re.search(rb"(?i)WEBSERVICE\s*\(|DDE\s*\(|file:|https?://", formula):
                        raise ValueError("External-access formulas are outside the supported scope")


def call(trial, request):
    state = load_state(trial)
    if state["status"] not in ("prepared", "running"):
        raise ValueError("No tools after submission or exhaustion")
    now = time.time()
    if state["started_at"] is None:
        state["started_at"] = now
    if state["tool_calls"] >= state["budget"]["max_tool_calls"] or now - state["started_at"] >= state["budget"]["wall_seconds"]:
        state["status"] = "exhausted"
        write(state_path(trial), state)
        raise ValueError("Trial budget exhausted")
    state["tool_calls"] += 1
    state["status"] = "running"
    write(state_path(trial), state)
    ws = workspace(trial)
    control = state_path(trial).parent
    number = state["tool_calls"]
    started = time.monotonic()
    remaining = state["budget"]["wall_seconds"] - (now - state["started_at"])
    timeout = max(1, min(state["budget"]["command_seconds"], remaining))
    try:
        if request.get("action") == "python":
            code = request.get("code")
            if not isinstance(code, str) or len(code) > 100000:
                raise ValueError("Expected Python source under 100k characters")
            # Exclusive creation prevents pre-created links from redirecting writes.
            script = safe_workspace_target(trial, f".tool-{number}.py")
            with script.open("x") as stream:
                stream.write(code)
            clean_env = {"PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8", "TMPDIR": str(ws / "tmp"),
                         "PYTHONDONTWRITEBYTECODE": "1"}
            logfile = control / f"tool-{number}.output"
            with logfile.open("w") as stream:
                proc = subprocess.Popen(["/usr/bin/sandbox-exec", "-f", str(control / "tool-sandbox.sb"),
                                         str(PYTHON), str(script)], cwd=ws, env=clean_env,
                                        stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
                timed_out = False
                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                finally:
                    # Do not leave background descendants running across tool calls.
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
            with logfile.open() as stream:
                text = stream.read(state["budget"]["max_result_chars"] + 1)
            result = {"exit_code": proc.returncode, "timed_out": timed_out,
                      "output": text[:state["budget"]["max_result_chars"]],
                      "output_truncated": len(text) > state["budget"]["max_result_chars"]}
        elif request.get("action") == "recalculate":
            path = ws / "output.xlsx"
            validate_output(path)
            # Dedicated, cleared staging directory; never let the model name host paths.
            stage = control / "recalc-source"
            stage.mkdir(exist_ok=True)
            shutil.copy2(path, stage / "artifact_output.xlsx")
            out = trusted(f"tool-{number}-recalculate", [PYTHON, UPSTREAM / "evaluation/recalc.py", "--mode", "outputs",
                                                       "--path", stage, "--engine", "libreoffice"], control, control / f"tool-{number}-cache", timeout=timeout)
            computed = Path(out.splitlines()[-1]) / "artifact_output.xlsx"
            shutil.copy2(computed, safe_workspace_target(trial, "recalculated.xlsx"))
            result = {"status": "recalculated", "file": "recalculated.xlsx", "reference_used": False}
        elif request.get("action") == "submit":
            path = ws / "output.xlsx"
            validate_output(path)
            if sha(ws / "input.xlsx") != state["input_sha256"]:
                raise ValueError("Input file was modified")
            dest = control / "submission/output.xlsx"
            dest.parent.mkdir()
            shutil.copy2(path, dest)
            state.update(status="submitted", submission_sha256=sha(dest), submitted_at=time.time())
            result = {"status": "submitted"}
        else:
            raise ValueError("Unknown tool action")
    except Exception as exc:
        result = {"error": f"{type(exc).__name__}: {exc}"}
    result["seconds"] = round(time.monotonic() - started, 4)
    result["budget_remaining"] = {"tool_requests": max(0, state["budget"]["max_tool_calls"] - state["tool_calls"]),
                                  "seconds": round(max(0, state["budget"]["wall_seconds"] - (time.time() - state["started_at"])), 1)}
    write(state_path(trial), state)
    with (control / "trajectory.jsonl").open("a") as stream:
        stream.write(json.dumps({"sequence": number, "request": request, "response": result}, ensure_ascii=False) + "\n")
    return result


def grade(trial):
    state = load_state(trial)
    if state["status"] != "submitted":
        raise ValueError("Only a sealed submission can be graded, once")
    if version() != state["engine"]:
        raise ValueError("Calculation engine changed during the trial")
    control = state_path(trial).parent
    submission = control / "submission/output.xlsx"
    if sha(submission) != state["submission_sha256"]:
        raise ValueError("Sealed submission was altered")
    row = row_for(state["task_id"])
    evaluator = control / "evaluation"
    dataset = evaluator / "data/Debugging"
    for key in ("spreadsheet_path", "golden_response_path"):
        extract(row[key], dataset / row[key])
    write(dataset / "dataset.json", [row])
    outputs = evaluator / "outputs"
    outputs.mkdir()
    shutil.copy2(submission, outputs / (row["id"] + "_output.xlsx"))
    source_hashes = {key: sha(dataset / row[key]) for key in ("spreadsheet_path", "golden_response_path")}
    cache = evaluator / "cache"
    try:
        dataset_mirror = Path(trusted("recalculate-reference-input", [PYTHON, UPSTREAM / "evaluation/recalc.py", "--mode", "dataset",
                                                                    "--path", dataset, "--engine", "libreoffice"], evaluator, cache).splitlines()[-1])
        output_mirror = Path(trusted("recalculate-submission", [PYTHON, UPSTREAM / "evaluation/recalc.py", "--mode", "outputs",
                                                               "--path", outputs, "--engine", "libreoffice"], evaluator, cache).splitlines()[-1])
        trusted("score", [PYTHON, UPSTREAM / "evaluation/evaluation.py", "--model", "trial", "--dataset", "Debugging",
                          "--dataset-dir", dataset_mirror, "--outputs-dir", output_mirror, "--orig-outputs-dir", outputs,
                          "--workers", "1"], evaluator, cache)
        raw = read(evaluator / "results/Debugging/trial_Debugging__regression.json")
        score = raw["scores"][0]
        summary = {"trial": trial, "task_id": state["task_id"], "arm": state["arm"], "purpose": state["purpose"],
                   "engine": state["engine"], "accuracy": raw["accuracy"], "regression_accuracy": raw["regression_accuracy"],
                   "modification_accuracy": raw["modification_accuracy"], "not_graded": raw["not_graded"],
                   "missing_outputs": raw["missing_outputs"], "error_message": score.get("error_message", ""),
                   "modification_failure_count": len(score.get("modification_failures", [])),
                   "regression_failure_count": len(score.get("regression_failures", [])),
                   "regression_failures_overflow": score.get("regression_failures_overflow", 0),
                   "tool_calls": state["tool_calls"], "model_run_verified": state["model_run_verified"],
                   "input_tokens": state["input_tokens"], "output_tokens": state["output_tokens"],
                   "original_files_unchanged": all(sha(dataset / row[k]) == v for k, v in source_hashes.items())}
        state["status"] = "graded"
        write(control / "score.json", summary)
    except Exception as exc:
        state["status"] = "evaluation_error"
        state["evaluation_error"] = f"{type(exc).__name__}: {exc}"
        write(state_path(trial), state)
        raise
    write(state_path(trial), state)
    return summary


def control(mode, task_id="01_01"):
    """Engineering-only references are never counted as bare-agent results."""
    info = prepare(task_id, purpose="engineering")
    trial = info["trial"]
    state = load_state(trial)
    state["control_mode"] = mode
    write(state_path(trial), state)
    ws = workspace(trial)
    ctl = state_path(trial).parent
    if mode == "edits":
        row = row_for(task_id)
        golden = ctl / "oracle-only/reference.xlsx"
        extract(row["golden_response_path"], golden)
        trusted("oracle", [PYTHON, UPSTREAM / "harbor/oracle/apply_edits.py", "--with-constants",
                           ctl / "input-source/input_output.xlsx", golden, ws / "input.xlsx", ws / "output.xlsx"], ctl, ctl / "oracle-cache")
        result = call(trial, {"action": "submit"})
    elif mode == "unchanged":
        result = call(trial, {"action": "python", "code": "import shutil\nshutil.copy2('input.xlsx', 'output.xlsx')\nprint('copied input')"})
        if result.get("exit_code") != 0:
            raise RuntimeError(f"Sandboxed control failed: {result}")
        result = call(trial, {"action": "submit"})
    else:
        raise ValueError("Unknown control")
    if result.get("status") != "submitted":
        raise RuntimeError(f"Submission failed: {result}")
    return grade(trial)


def main():
    ap = argparse.ArgumentParser()
    commands = ap.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("task_id")
    p.add_argument("--arm", choices=["bare", "v1", "v2"], default="bare")
    p.add_argument("--skill")
    p = commands.add_parser("tool")
    p.add_argument("trial")
    p.add_argument("request_file")
    p = commands.add_parser("grade")
    p.add_argument("trial")
    p = commands.add_parser("control")
    p.add_argument("mode", choices=["edits", "unchanged"])
    commands.add_parser("split")
    args = ap.parse_args()
    if args.command == "prepare":
        result = prepare(args.task_id, args.arm, args.skill)
    elif args.command == "tool":
        result = call(args.trial, read(args.request_file))
    elif args.command == "grade":
        result = grade(args.trial)
    elif args.command == "control":
        result = control(args.mode)
    else:
        result = {k: split()[k] for k in ("groups", "counts")}
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
