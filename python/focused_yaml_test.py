#!/usr/bin/env python3
"""
Focused YAML testing - only 4 specific files
Tests: lessagents, lessagents2, alreadythere, nogoals
"""

import os
import subprocess
import glob
import yaml
import gc
import time
import shutil
from pathlib import Path
from typing import Dict, List, Any

ROOT = Path(__file__).resolve().parents[1]
PY = "python3"
OLD = ROOT / "python" / "itacbs_wrapper.py"
NEW = ROOT / "python" / "itacbspython.py"

# Only test these 4 specific files
TEST_FILES = [
    "lessagents.yaml",
    "lessagents2.yaml", 
    "alreadythere.yaml",
    "nogoals.yaml"
]

def run_controller_simple(script_path: Path, yaml_name: str, out_name: str, cycles: int = 3):
    """Run controller with minimal setup"""
    # Build input sequence
    seq = []
    for i in range(cycles):
        seq.append("print")
        seq.append("run")
    inp = f"{yaml_name}\n{out_name}\n" + "\n".join(seq) + "\nquit\n"
    
    # Clean temp files
    for temp_file in glob.glob("temp_input_*.yaml"):
        try:
            os.remove(temp_file)
        except:
            pass
    
    # Run with environment
    env = os.environ.copy()
    env["SKIP_TEMP_CLEANUP"] = "1"
    
    try:
        proc = subprocess.run(
            [PY, str(script_path)], 
            input=inp, 
            text=True, 
            capture_output=True, 
            cwd=str(ROOT), 
            env=env,
            timeout=30  # 30 second timeout
        )
        
        # Immediately capture temp files before they get cleaned up
        temp_yamls = sorted(glob.glob("temp_input_*.yaml"))
        
        # Copy temp files to a safe location for analysis
        copied_files = []
        for temp_file in temp_yamls:
            try:
                safe_name = f"analysis_{yaml_name}_{os.path.basename(temp_file)}"
                shutil.copy2(temp_file, safe_name)
                copied_files.append(safe_name)
            except Exception as e:
                print(f"    Warning: Could not copy {temp_file}: {e}")
        
        return proc.returncode, proc.stdout, proc.stderr, copied_files
        
    except subprocess.TimeoutExpired:
        return -1, "", "Timeout", []

def test_single_yaml(yaml_name: str) -> Dict[str, Any]:
    """Test a single YAML file"""
    print(f"\n--- Testing {yaml_name} ---")
    
    # Check if file exists
    yaml_path = ROOT / "map_file" / yaml_name
    if not yaml_path.exists():
        return {
            "yaml_name": yaml_name,
            "status": "FILE_NOT_FOUND",
            "summary": "✗ File missing"
        }
    
    # Run old controller
    print(f"  Old controller...")
    old_rc, old_out, old_err, old_temp_yamls = run_controller_simple(OLD, yaml_name, f"old_{yaml_name}", 3)
    
    time.sleep(1)  # Brief pause
    
    # Run new controller
    print(f"  New controller...")
    new_rc, new_out, new_err, new_temp_yamls = run_controller_simple(NEW, yaml_name, f"new_{yaml_name}", 3)
    
    # Analyze results
    analysis = {
        "yaml_name": yaml_name,
        "old_files": len(old_temp_yamls),
        "new_files": len(new_temp_yamls),
        "old_rc": old_rc,
        "new_rc": new_rc,
        "issues": [],
        "summary": ""
    }
    
    # Check for issues
    if old_rc != 0 or new_rc != 0:
        analysis["issues"].append("Non-zero exit codes")
    
    if "executable not found" in old_out or "executable not found" in new_out:
        analysis["issues"].append("Missing executable")
    
    if "No goals available" in old_out or "No goals available" in new_out:
        analysis["issues"].append("Goal depletion")
    
    if "BLOCKED" in old_out or "no valid path" in old_out:
        analysis["issues"].append("Blocked agents")
    
    if "timed out" in old_out or "timed out" in new_out:
        analysis["issues"].append("Timeout")
    
    if len(old_temp_yamls) != len(new_temp_yamls):
        analysis["issues"].append(f"File count: {len(old_temp_yamls)} vs {len(new_temp_yamls)}")
    
    # Quick YAML comparison if files exist
    if old_temp_yamls and new_temp_yamls:
        try:
            with open(old_temp_yamls[0], 'r') as f:
                old_yaml = yaml.safe_load(f) or {}
            with open(new_temp_yamls[0], 'r') as f:
                new_yaml = yaml.safe_load(f) or {}
            
            old_agents = old_yaml.get('agents', [])
            new_agents = new_yaml.get('agents', [])
            
            if len(old_agents) != len(new_agents):
                analysis["issues"].append(f"Agent count: {len(old_agents)} vs {len(new_agents)}")
            
            # Compare goal assignments
            if old_agents and new_agents:
                for i, (old_agent, new_agent) in enumerate(zip(old_agents, new_agents)):
                    old_goals = old_agent.get('potentialGoals', [])
                    new_goals = new_agent.get('potentialGoals', [])
                    
                    if len(old_goals) != len(new_goals):
                        analysis["issues"].append(f"Agent {i} goals: {len(old_goals)} vs {len(new_goals)}")
                        
        except Exception as e:
            analysis["issues"].append(f"YAML error: {str(e)[:50]}")
    
    # Clean up copied files
    for temp_file in old_temp_yamls + new_temp_yamls:
        try:
            os.remove(temp_file)
        except:
            pass
    
    # Generate summary
    if analysis["issues"]:
        analysis["summary"] = f"🚨 Issues: {', '.join(analysis['issues'])}"
    else:
        analysis["summary"] = "✓ No issues"
    
    print(f"  Result: {analysis['summary']}")
    
    # Clean up (already done above)
    
    gc.collect()
    return analysis

def main():
    print("=== FOCUSED YAML COMPARISON ===")
    print(f"Testing: {TEST_FILES}")
    print("=" * 50)
    
    results = []
    
    for i, yaml_name in enumerate(TEST_FILES, 1):
        print(f"\n[{i}/4] {yaml_name}")
        result = test_single_yaml(yaml_name)
        results.append(result)
        time.sleep(1)  # Brief pause between tests
    
    # Summary
    print(f"\n{'='*50}")
    print("=== FINAL RESULTS ===")
    print(f"{'='*50}")
    
    for result in results:
        yaml_name = result["yaml_name"]
        summary = result.get("summary", "Unknown")
        print(f"{yaml_name:20} {summary}")
        
        if result.get("issues"):
            for issue in result["issues"]:
                print(f"{'':20}   - {issue}")
    
    # Count issues
    total_issues = sum(len(result.get("issues", [])) for result in results)
    clean_tests = sum(1 for result in results if not result.get("issues"))
    
    print(f"\n--- STATS ---")
    print(f"Files tested: {len(results)}")
    print(f"Clean tests: {clean_tests}")
    print(f"Total issues: {total_issues}")

if __name__ == "__main__":
    main()
