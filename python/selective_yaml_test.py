#!/usr/bin/env python3
"""
Selective YAML testing with memory management
Tests only key YAML files with reduced alternations to prevent VM crashes
"""

import os
import subprocess
import glob
import yaml
import shutil
import gc
import time
from pathlib import Path
from typing import Dict, List, Any, Tuple

ROOT = Path(__file__).resolve().parents[1]
PY = "python3"
OLD = ROOT / "python" / "itacbs_wrapper.py"
NEW = ROOT / "python" / "itacbspython.py"
OUT_DIR = ROOT / "outputs" / "selective_test"

# Key YAML files to test (strategically selected for edge cases)
KEY_YAML_FILES = [
    "lessagents.yaml",      # Standard case
    "lessagents2.yaml",     # Similar to lessagents
    "debug_data.yaml",      # Debug case
    "nogoals.yaml",         # Edge case: no goals
    "test.yaml"             # Basic test case
]

def run_controller_lightweight(script_path: Path, yaml_name: str, out_name: str, cycles: int = 3):
    """Run controller with minimal resource usage"""
    # Build input: filename lines, then alternating print/run cycles, then quit
    seq = []
    for i in range(cycles):
        seq.append("print")
        seq.append("run")
    inp = f"{yaml_name}\n{out_name}\n" + "\n".join(seq) + "\nquit\n"
    
    # Clean up any existing temp files first
    for temp_file in glob.glob("temp_input_*.yaml"):
        try:
            os.remove(temp_file)
        except:
            pass
    
    # Run with memory constraints
    env = os.environ.copy()
    env["SKIP_TEMP_CLEANUP"] = "1"
    env["PYTHONUNBUFFERED"] = "1"  # Reduce buffering
    
    # Run with timeout to prevent hanging
    try:
        proc = subprocess.run(
            [PY, str(script_path)], 
            input=inp, 
            text=True, 
            capture_output=True, 
            cwd=str(ROOT), 
            env=env,
            timeout=60  # 1 minute timeout per test
        )
        
        # Find temp files created
        temp_yamls = sorted(glob.glob("temp_input_*.yaml"))
        
        return proc.returncode, proc.stdout, proc.stderr, temp_yamls
        
    except subprocess.TimeoutExpired:
        print(f"  ⚠ Timeout after 60 seconds for {yaml_name}")
        return -1, "", "Timeout", []

def analyze_yaml_behavior_safe(yaml_name: str, cycles: int = 3) -> Dict[str, Any]:
    """Safely analyze behavior of a single YAML file with memory management"""
    print(f"\n--- Testing {yaml_name} (max {cycles} cycles) ---")
    
    # Force garbage collection before starting
    gc.collect()
    
    try:
        # Run old controller
        print(f"  Old controller...")
        old_rc, old_out, old_err, old_temp_yamls = run_controller_lightweight(OLD, yaml_name, f"result_old_{yaml_name}", cycles)
        
        # Small delay to let system recover
        time.sleep(1)
        
        # Run new controller  
        print(f"  New controller...")
        new_rc, new_out, new_err, new_temp_yamls = run_controller_lightweight(NEW, yaml_name, f"result_new_{yaml_name}", cycles)
        
        # Analyze behavior
        analysis = {
            "yaml_name": yaml_name,
            "old_files": len(old_temp_yamls),
            "new_files": len(new_temp_yamls),
            "old_rc": old_rc,
            "new_rc": new_rc,
            "edge_cases": [],
            "differences": [],
            "summary": ""
        }
        
        # Look for edge cases
        if "executable not found" in old_out or "executable not found" in new_out:
            analysis["edge_cases"].append("Missing executable")
        
        if "No goals available" in old_out or "No goals available" in new_out:
            analysis["edge_cases"].append("Goal depletion")
        
        if "BLOCKED" in old_out or "no valid path" in old_out:
            analysis["edge_cases"].append("Blocked agents")
        
        if "timed out" in old_out or "timed out" in new_out:
            analysis["edge_cases"].append("Timeout")
        
        if len(old_temp_yamls) != len(new_temp_yamls):
            analysis["edge_cases"].append(f"File count mismatch: {len(old_temp_yamls)} vs {len(new_temp_yamls)}")
        
        # Quick comparison of first temp file if both exist
        if old_temp_yamls and new_temp_yamls:
            try:
                with open(old_temp_yamls[0], 'r') as f:
                    old_yaml = yaml.safe_load(f) or {}
                with open(new_temp_yamls[0], 'r') as f:
                    new_yaml = yaml.safe_load(f) or {}
                
                old_agents = old_yaml.get('agents', [])
                new_agents = new_yaml.get('agents', [])
                
                if old_agents and new_agents:
                    old_goals = [len(agent.get('potentialGoals', [])) for agent in old_agents]
                    new_goals = [len(agent.get('potentialGoals', [])) for agent in new_agents]
                    
                    if old_goals != new_goals:
                        analysis["differences"].append(f"Goal assignment: old={old_goals}, new={new_goals}")
                        
            except Exception as e:
                analysis["edge_cases"].append(f"YAML parsing error: {e}")
        
        # Generate summary
        if analysis["edge_cases"]:
            analysis["summary"] = f"🚨 Edge cases: {', '.join(analysis['edge_cases'])}"
        elif analysis["differences"]:
            analysis["summary"] = f"⚠ Differences: {', '.join(analysis['differences'])}"
        else:
            analysis["summary"] = "✓ No issues detected"
        
        print(f"  Result: {analysis['summary']}")
        
        # Clean up temp files
        for temp_file in old_temp_yamls + new_temp_yamls:
            try:
                os.remove(temp_file)
            except:
                pass
        
        # Force garbage collection after each test
        gc.collect()
        
        return analysis
        
    except Exception as e:
        print(f"  ✗ Error: {e}")
        return {
            "yaml_name": yaml_name,
            "error": str(e),
            "edge_cases": ["Test failed"],
            "summary": f"✗ Failed: {e}"
        }

def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    
    print("=== SELECTIVE YAML ANALYSIS (Memory-Safe) ===")
    print(f"Testing {len(KEY_YAML_FILES)} key files with 3 cycles each")
    print(f"Files: {KEY_YAML_FILES}")
    
    results = []
    
    for i, yaml_name in enumerate(KEY_YAML_FILES, 1):
        print(f"\n[{i}/{len(KEY_YAML_FILES)}] Processing {yaml_name}...")
        
        # Check if file exists
        yaml_path = ROOT / "map_file" / yaml_name
        if not yaml_path.exists():
            print(f"  ⚠ File not found: {yaml_name}")
            results.append({
                "yaml_name": yaml_name,
                "error": "File not found",
                "summary": "✗ File missing"
            })
            continue
        
        # Run analysis
        analysis = analyze_yaml_behavior_safe(yaml_name, cycles=3)
        results.append(analysis)
        
        # Small delay between tests
        time.sleep(2)
    
    # Generate summary
    print(f"\n{'='*60}")
    print("=== SUMMARY ===")
    print(f"{'='*60}")
    
    edge_cases = set()
    total_differences = 0
    successful_tests = 0
    
    for result in results:
        yaml_name = result["yaml_name"]
        print(f"\n{yaml_name}: {result.get('summary', 'Unknown')}")
        
        if "error" not in result:
            successful_tests += 1
            
        if result.get("edge_cases"):
            for edge_case in result["edge_cases"]:
                edge_cases.add(edge_case)
        
        if result.get("differences"):
            total_differences += len(result["differences"])
    
    print(f"\n--- FINAL STATS ---")
    print(f"Files tested: {len(results)}")
    print(f"Successful: {successful_tests}")
    print(f"Total differences: {total_differences}")
    print(f"Unique edge cases: {len(edge_cases)}")
    
    if edge_cases:
        print(f"\nEdge cases found:")
        for i, edge_case in enumerate(sorted(edge_cases), 1):
            print(f"  {i}. {edge_case}")
    
    # Save results
    report_file = OUT_DIR / "selective_test_report.txt"
    with open(report_file, 'w') as f:
        f.write("SELECTIVE YAML TEST REPORT\n")
        f.write("=" * 30 + "\n\n")
        for result in results:
            f.write(f"{result['yaml_name']}: {result.get('summary', 'Unknown')}\n")
            if result.get('edge_cases'):
                f.write(f"  Edge cases: {result['edge_cases']}\n")
            if result.get('differences'):
                f.write(f"  Differences: {result['differences']}\n")
            f.write("\n")
    
    print(f"\nReport saved to: {report_file}")

if __name__ == "__main__":
    main()






