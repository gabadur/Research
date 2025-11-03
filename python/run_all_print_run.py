#!/usr/bin/env python3
import os
import subprocess
import glob
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = "python3"
OLD = ROOT / "python" / "itacbs_wrapper.py"
NEW = ROOT / "python" / "itacbspython.py"
OUT_DIR = ROOT / "outputs" / "parity_runs"

def run_controller(script_path: Path, yaml_name: str, out_name: str, goal_style: str | None = None, cycles: int = 10):
    # Build input: filename lines, then 10 alternating print/run cycles, then quit
    seq = []
    for _ in range(cycles):
        seq.append("print")
        seq.append("run")
    inp = f"{yaml_name}\n{out_name}\n" + "\n".join(seq) + "\nquit\n"
    env = os.environ.copy()
    if goal_style:
        env["GOAL_RENDER_STYLE"] = goal_style
    proc = subprocess.run([PY, str(script_path)], input=inp, text=True, capture_output=True, cwd=str(ROOT), env=env)
    return proc.returncode, proc.stdout, proc.stderr, None

def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    yaml_files = sorted(glob.glob(str(ROOT / "map_file" / "*.yaml")))
    summary = []
    def to_s(x):
        if isinstance(x, bytes):
            try:
                return x.decode()
            except Exception:
                return x.decode(errors="ignore")
        return x if isinstance(x, str) else str(x)
    timeouts = []
    for yf in yaml_files:
        yname = os.path.basename(yf)
        old_rc, old_out, old_err, old_flag = run_controller(OLD, yname, "result_old.yaml")
        new_rc, new_out, new_err, new_flag = run_controller(NEW, yname, "result_new.yaml", goal_style="label")

        # Save logs
        (OUT_DIR / f"old_{yname}.log").write_text(to_s(old_out))
        (OUT_DIR / f"new_{yname}.log").write_text(to_s(new_out))

        # Derive status lines
        def status_from(out: str):
            if "ITACBS executable not found" in out:
                return "exec_missing"
            if "execution completed" in out or "execution completed successfully" in out:
                return "run_ok"
            if "execution failed" in out or "timed out" in out:
                return "run_fail"
            return "print_only"

        old_status = "timeout" if old_flag == "timeout" else status_from(old_out)
        new_status = "timeout" if new_flag == "timeout" else status_from(new_out)
        if old_status == "timeout" or new_status == "timeout":
            timeouts.append(yname)
        summary.append((yname, old_status, new_status))

    # Print summary
    print("=== Print→Run→Print Summary ===")
    for yname, os_, ns_ in summary:
        print(f"{yname}: old={os_}, new={ns_}")
    print(f"Logs saved to: {OUT_DIR}")
    if timeouts:
        print("\nTimeouts (forced closed after 10s):")
        for y in timeouts:
            print(f" - {y}")

if __name__ == "__main__":
    main()



