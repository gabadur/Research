#!/usr/bin/env python3
import os
import subprocess
import glob

ROOT = os.path.dirname(os.path.dirname(__file__))
PY = "python3"
OLD = os.path.join(ROOT, "python", "itacbs_wrapper.py")
NEW = os.path.join(ROOT, "python", "itacbspython.py")

def run_cmd(cmd, input_text):
    p = subprocess.run(cmd, input=input_text, text=True, capture_output=True, cwd=ROOT)
    return p.returncode, p.stdout, p.stderr

def extract_ascii(stdout):
    lines = stdout.splitlines()
    # Capture lines from header "ASCII Map" until an empty line after it
    cap = []
    capture = False
    for ln in lines:
        if ln.strip().startswith("ASCII Map"):
            capture = True
            continue
        if capture:
            if ln.strip() == "":
                break
            cap.append(ln)
    return "\n".join(cap)

def main():
    yaml_files = sorted(glob.glob(os.path.join(ROOT, "map_file", "*.yaml")))
    results = []
    for yf in yaml_files:
        yname = os.path.basename(yf)
        # Old
        old_in = f"{yname}\nresult_old.yaml\nprint\nquit\n"
        rc_old, out_old, err_old = run_cmd([PY, OLD], old_in)
        # New (force old-style labels for closer parity)
        env = os.environ.copy()
        env['GOAL_RENDER_STYLE'] = 'label'
        pnew = subprocess.run([PY, NEW], input=f"{yname}\nresult_new.yaml\nprint\nquit\n", text=True, capture_output=True, cwd=ROOT, env=env)
        rc_new, out_new, err_new = pnew.returncode, pnew.stdout, pnew.stderr

        a_old = extract_ascii(out_old)
        a_new = extract_ascii(out_new)
        same = (a_old == a_new)
        results.append((yname, same, a_old, a_new))

    print("=== Parity Report (ASCII print) ===")
    mismatches = 0
    for yname, same, a_old, a_new in results:
        if same:
            print(f"[OK] {yname}")
        else:
            mismatches += 1
            print(f"[DIFF] {yname}")
            print("--- OLD ---")
            print(a_old)
            print("--- NEW ---")
            print(a_new)
            print("============")
    print(f"Total: {len(results)}, Mismatches: {mismatches}")

if __name__ == "__main__":
    main()



















