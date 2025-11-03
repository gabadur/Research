#!/usr/bin/env python3
import os
import subprocess
import glob
import yaml
import shutil
from pathlib import Path
from typing import Dict, List, Any, Tuple

ROOT = Path(__file__).resolve().parents[1]
PY = "python3"
OLD = ROOT / "python" / "itacbs_wrapper.py"
NEW = ROOT / "python" / "itacbspython.py"
OUT_DIR = ROOT / "outputs" / "yaml_comparison"

def run_controller_and_capture_temp_yamls(script_path: Path, yaml_name: str, out_name: str, cycles: int = 10):
    """Run controller and capture all temp YAML files generated during the session"""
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
    
    # Run the controller with a modified environment that prevents cleanup
    env = os.environ.copy()
    env["SKIP_TEMP_CLEANUP"] = "1"  # Signal to skip cleanup
    
    # Run the controller
    proc = subprocess.run([PY, str(script_path)], input=inp, text=True, capture_output=True, cwd=str(ROOT), env=env)
    
    # Find all temp YAML files created during this run
    temp_yamls = sorted(glob.glob("temp_input_*.yaml"))
    
    return proc.returncode, proc.stdout, proc.stderr, temp_yamls

def load_yaml_safely(filepath: str) -> Dict[str, Any]:
    """Load YAML file safely, return empty dict if fails"""
    try:
        with open(filepath, 'r') as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        print(f"Warning: Could not load {filepath}: {e}")
        return {}

def compare_yaml_content(yaml1: Dict[str, Any], yaml2: Dict[str, Any], name1: str, name2: str) -> List[str]:
    """Compare two YAML contents and return list of differences"""
    differences = []
    
    # Compare top-level keys
    keys1 = set(yaml1.keys())
    keys2 = set(yaml2.keys())
    
    if keys1 != keys2:
        differences.append(f"Top-level keys differ: {keys1} vs {keys2}")
    
    # Compare agents section
    agents1 = yaml1.get('agents', [])
    agents2 = yaml2.get('agents', [])
    
    if len(agents1) != len(agents2):
        differences.append(f"Different number of agents: {len(agents1)} vs {len(agents2)}")
    
    for i, (a1, a2) in enumerate(zip(agents1, agents2)):
        # Compare agent names
        if a1.get('name') != a2.get('name'):
            differences.append(f"Agent {i} name differs: {a1.get('name')} vs {a2.get('name')}")
        
        # Compare start positions
        start1 = a1.get('start', [])
        start2 = a2.get('start', [])
        if start1 != start2:
            differences.append(f"Agent {i} ({a1.get('name')}) start differs: {start1} vs {start2}")
        
        # Compare potential goals
        goals1 = a1.get('potentialGoals', [])
        goals2 = a2.get('potentialGoals', [])
        if goals1 != goals2:
            differences.append(f"Agent {i} ({a1.get('name')}) goals differ: {goals1} vs {goals2}")
    
    # Compare map section
    map1 = yaml1.get('map', {})
    map2 = yaml2.get('map', {})
    if map1 != map2:
        differences.append(f"Map section differs: {map1} vs {map2}")
    
    return differences

def analyze_yaml_behavior(yaml_name: str) -> Dict[str, Any]:
    """Analyze behavior of a single YAML file"""
    print(f"\n{'='*60}")
    print(f"=== Analyzing {yaml_name} ===")
    print(f"{'='*60}")
    
    # Run old controller
    print(f"Running old controller...")
    old_rc, old_out, old_err, old_temp_yamls = run_controller_and_capture_temp_yamls(OLD, yaml_name, f"result_old_{yaml_name}")
    
    # Run new controller  
    print(f"Running new controller...")
    new_rc, new_out, new_err, new_temp_yamls = run_controller_and_capture_temp_yamls(NEW, yaml_name, f"result_new_{yaml_name}")
    
    # Analyze the behavior patterns
    analysis = {
        "yaml_name": yaml_name,
        "old_files": len(old_temp_yamls),
        "new_files": len(new_temp_yamls),
        "old_rc": old_rc,
        "new_rc": new_rc,
        "old_output": old_out,
        "new_output": new_out,
        "differences": [],
        "edge_cases": []
    }
    
    # Look for edge cases in the outputs
    if "executable not found" in old_out or "executable not found" in new_out:
        analysis["edge_cases"].append("Missing ITACBS executable")
    
    if "No goals available" in old_out or "No goals available" in new_out:
        analysis["edge_cases"].append("Goal depletion scenario")
    
    if "BLOCKED" in old_out or "no valid path" in old_out:
        analysis["edge_cases"].append("Blocked agents (A* unreachable)")
    
    if "timed out" in old_out or "timed out" in new_out:
        analysis["edge_cases"].append("Execution timeout")
    
    if len(old_temp_yamls) != len(new_temp_yamls):
        analysis["edge_cases"].append(f"Different number of temp files: {len(old_temp_yamls)} vs {len(new_temp_yamls)}")
    
    # Compare a few key temp files if they exist
    if old_temp_yamls and new_temp_yamls:
        # Compare first temp file
        old_yaml1 = load_yaml_safely(old_temp_yamls[0])
        new_yaml1 = load_yaml_safely(new_temp_yamls[0])
        differences = compare_yaml_content(old_yaml1, new_yaml1, "old", "new")
        analysis["differences"] = differences
        
        # Check goal assignment patterns
        old_agents = old_yaml1.get('agents', [])
        new_agents = new_yaml1.get('agents', [])
        
        if old_agents and new_agents:
            old_goal_counts = [len(agent.get('potentialGoals', [])) for agent in old_agents]
            new_goal_counts = [len(agent.get('potentialGoals', [])) for agent in new_agents]
            
            if old_goal_counts != new_goal_counts:
                analysis["edge_cases"].append(f"Different goal assignment: old={old_goal_counts}, new={new_goal_counts}")
    
    return analysis

def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    
    # Get all YAML files
    yaml_files = sorted(glob.glob(str(ROOT / "map_file" / "*.yaml")))
    yaml_names = [os.path.basename(f) for f in yaml_files]
    
    print(f"=== Analyzing All YAML Files ===")
    print(f"Found {len(yaml_names)} YAML files: {yaml_names}")
    
    all_analyses = []
    
    for yaml_name in yaml_names:
        try:
            analysis = analyze_yaml_behavior(yaml_name)
            all_analyses.append(analysis)
        except Exception as e:
            print(f"Error analyzing {yaml_name}: {e}")
            all_analyses.append({
                "yaml_name": yaml_name,
                "error": str(e),
                "edge_cases": ["Analysis failed"]
            })
    
    # Summary report
    print(f"\n{'='*80}")
    print(f"=== COMPREHENSIVE ANALYSIS SUMMARY ===")
    print(f"{'='*80}")
    
    edge_cases_found = set()
    total_differences = 0
    successful_tests = 0
    
    for analysis in all_analyses:
        yaml_name = analysis["yaml_name"]
        print(f"\n{yaml_name}:")
        
        if "error" in analysis:
            print(f"  ✗ ERROR: {analysis['error']}")
            continue
            
        successful_tests += 1
        print(f"  Files: old={analysis['old_files']}, new={analysis['new_files']}")
        print(f"  Return codes: old={analysis['old_rc']}, new={analysis['new_rc']}")
        
        if analysis["differences"]:
            print(f"  ✗ {len(analysis['differences'])} differences found")
            total_differences += len(analysis["differences"])
        else:
            print(f"  ✓ No differences found")
        
        if analysis["edge_cases"]:
            print(f"  🚨 Edge cases: {', '.join(analysis['edge_cases'])}")
            for edge_case in analysis["edge_cases"]:
                edge_cases_found.add(edge_case)
        else:
            print(f"  ✓ No edge cases detected")
    
    print(f"\n{'='*80}")
    print(f"=== FINAL SUMMARY ===")
    print(f"{'='*80}")
    print(f"Total YAML files tested: {len(yaml_names)}")
    print(f"Successful analyses: {successful_tests}")
    print(f"Total differences found: {total_differences}")
    print(f"Unique edge cases discovered: {len(edge_cases_found)}")
    
    if edge_cases_found:
        print(f"\nEdge cases found:")
        for i, edge_case in enumerate(sorted(edge_cases_found), 1):
            print(f"  {i}. {edge_case}")
    
    print(f"\nDetailed logs saved to: {OUT_DIR}")
    
    # Save comprehensive report
    report_file = OUT_DIR / "comprehensive_analysis_report.txt"
    with open(report_file, 'w') as f:
        f.write("COMPREHENSIVE YAML ANALYSIS REPORT\n")
        f.write("="*50 + "\n\n")
        
        for analysis in all_analyses:
            f.write(f"YAML: {analysis['yaml_name']}\n")
            if "error" in analysis:
                f.write(f"  ERROR: {analysis['error']}\n")
            else:
                f.write(f"  Files: old={analysis['old_files']}, new={analysis['new_files']}\n")
                f.write(f"  Return codes: old={analysis['old_rc']}, new={analysis['new_rc']}\n")
                f.write(f"  Differences: {len(analysis.get('differences', []))}\n")
                f.write(f"  Edge cases: {analysis.get('edge_cases', [])}\n")
            f.write("\n")
    
    print(f"Comprehensive report saved to: {report_file}")

if __name__ == "__main__":
    main()
