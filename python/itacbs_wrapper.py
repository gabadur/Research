#!/usr/bin/env python3
"""
ITACBS Python Wrapper - Simplified Version
Single file implementation with YAML-based goal management
"""

import yaml
import os
import subprocess
import heapq
from pathlib import Path
from typing import List, Tuple, Set, Dict, Any, Optional
from dataclasses import dataclass

# ANSI color codes for terminal output
class Colors:
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    WHITE = '\033[97m'
    BOLD = '\033[1m'
    END = '\033[0m'


@dataclass
class Location:
    """Represents a grid location (x, y) - matches C++ Location struct"""
    x: int
    y: int
    
    def __hash__(self):
        return hash((self.x, self.y))
    
    def __eq__(self, other):
        return self.x == other.x and self.y == other.y


@dataclass
class Agent:
    """Represents an agent with start position and potential goals"""
    name: str
    start: Tuple[int, int]  # (x, y)
    potential_goals: List[Tuple[int, int]]  # List of (x, y) positions


class ITACBSMapReader:
    """Python implementation that exactly matches C++ map reading logic"""
    
    def __init__(self):
        self.row_number = 0
        self.col_number = 0
        self.obstacles: Set[Location] = set()
        self.start_positions: Set[Location] = set()  # Track c positions from map files
        self.agents: List[Agent] = []
        self.goal_to_idx: Dict[Location, int] = {}
        self.idx_to_goal: Dict[int, Location] = {}
        self.map_filename = ""  # Store map filename for YAML generation
    
    def read_yaml_file(self, yaml_file_path: str) -> bool:
        """Read YAML file and parse map + agents - matches C++ init_map function"""
        try:
            with open(yaml_file_path, 'r') as file:
                config = yaml.safe_load(file)
            
            # Parse map - matches C++ logic exactly
            if not self._parse_map(config, yaml_file_path):
                return False
            
            # Parse agents - matches C++ logic exactly
            if not self._parse_agents(config):
                return False
            
            # Build goal mappings - matches C++ logic exactly
            self._build_goal_mappings()
            
            return True
            
        except Exception as e:
            print(f"Error reading YAML file: {e}")
            return False
    
    def _parse_map(self, config: Dict[str, Any], yaml_file_path: str) -> bool:
        """Parse map data - exactly matches C++ map parsing logic"""
        map_data = config.get("map")
        if not map_data:
            print("No map data found in YAML")
            return False
        
        # Check if map is inline (dict) or external file (string)
        if isinstance(map_data, dict):
            # Inline map format - matches C++ IsMap() check
            return self._parse_inline_map(map_data)
        else:
            # External map file - matches C++ logic
            return self._parse_external_map(map_data, yaml_file_path)
    
    def _parse_inline_map(self, map_data: Dict[str, Any]) -> bool:
        """Parse inline map data"""
        try:
            dimensions = map_data["dimensions"]
            self.row_number = dimensions[0]
            self.col_number = dimensions[1]
            
            for obstacle in map_data.get("obstacles", []):
                x, y = obstacle[0], obstacle[1]
                self.obstacles.add(Location(x, y))
            
            return True
        except Exception as e:
            print(f"Error parsing inline map: {e}")
            return False
    
    def _parse_external_map(self, map_filename: str, yaml_file_path: str) -> bool:
        """Parse external map file - matches C++ logic exactly"""
        try:
            # Construct full path to map file
            yaml_path = Path(yaml_file_path)
            yaml_dir = yaml_path.parent
            map_file_path = yaml_dir / map_filename
            self.map_filename = map_filename  # Store for YAML generation
            
            # Read map file - matches C++ map file reading logic
            ret_map, start_positions = self._read_map_file(str(map_file_path))
            if ret_map is None:
                return False
            
            self.row_number = len(ret_map)
            self.col_number = len(ret_map[0]) if ret_map else 0
            self.start_positions = start_positions
            
            # Convert map to obstacles - matches C++ logic
            for i in range(self.row_number):
                for j in range(self.col_number):
                    if ret_map[i][j]:  # True means obstacle
                        self.obstacles.add(Location(i, j))
            
            return True
        except Exception as e:
            print(f"Error parsing external map: {e}")
            return False
    
    def _read_map_file(self, map_file_path: str) -> tuple[List[List[bool]], Set[Location]]:
        """Read map file and return map grid + start positions - matches C++ logic"""
        try:
            with open(map_file_path, 'r') as file:
                lines = file.readlines()
            
            # Skip first 4 lines (header info) - matches C++ logic
            map_lines = lines[4:]
            
            ret_map: List[List[bool]] = []
            start_positions: Set[Location] = set()
            
            for i, line in enumerate(map_lines):
                row = []
                for j, char in enumerate(line):
                    if char == '\n':
                        break
                    elif char == '.':
                        row.append(False)  # Free space
                    elif char == 'c':
                        row.append(False)  # Free space but start position
                        start_positions.add(Location(i, j))
                    else:
                        row.append(True)   # Obstacle
                ret_map.append(row)
            
            return ret_map, start_positions
            
        except Exception as e:
            print(f"Unable to open map file {map_file_path}: {e}")
            return None, set()
    
    def _parse_agents(self, config: Dict[str, Any]) -> bool:
        """Parse agents data - matches C++ agent parsing logic"""
        try:
            agents_data = config.get("agents", [])
            
            for agent_data in agents_data:
                name = agent_data.get("name", "")
                start = tuple(agent_data["start"])  # [x, y] -> (x, y)
                
                # Handle both 'potentialGoals' and 'goal' formats
                if "potentialGoals" in agent_data:
                    potential_goals = [tuple(goal) for goal in agent_data["potentialGoals"]]
                elif "goal" in agent_data:
                    potential_goals = [tuple(agent_data["goal"])]
                else:
                    print(f"Agent {name} has no goals defined")
                    return False
                
                agent = Agent(name=name, start=start, potential_goals=potential_goals)
                self.agents.append(agent)
            
            return True
            
        except Exception as e:
            print(f"Error parsing agents: {e}")
            return False
    
    def _build_goal_mappings(self):
        """Build goal to index mappings - matches C++ goal mapping logic"""
        all_goal_locations = set()
        
        # Collect all unique goal locations
        for agent in self.agents:
            for goal in agent.potential_goals:
                all_goal_locations.add(Location(goal[0], goal[1]))
        
        # Build mappings - matches C++ logic exactly
        cnt = 0
        for location in all_goal_locations:
            self.goal_to_idx[location] = cnt
            self.idx_to_goal[cnt] = location
            cnt += 1
    
    def get_map_info(self) -> Dict[str, Any]:
        """Get map information for debugging/verification"""
        # Calculate current unique goals from all agents' potential goals
        current_unique_goals = set()
        for agent in self.agents:
            for goal in agent.potential_goals:
                current_unique_goals.add(goal)
        
        return {
            "dimensions": (self.row_number, self.col_number),
            "obstacle_count": len(self.obstacles),
            "start_positions_count": len(self.start_positions),
            "agent_count": len(self.agents),
            "unique_goals": len(current_unique_goals),
            "obstacles": [(loc.x, loc.y) for loc in self.obstacles],
            "start_positions": [(loc.x, loc.y) for loc in self.start_positions],
            "agents": [
                {
                    "name": agent.name,
                    "start": agent.start,
                    "potential_goals": agent.potential_goals,
                }
                for agent in self.agents
            ],
        }


def a_star_pathfinding(start: Tuple[int, int], 
                      goal: Tuple[int, int], 
                      map_reader: ITACBSMapReader) -> Optional[List[Tuple[int, int]]]:
    """
    A* pathfinding that respects obstacles from the map file
    Uses the same grid representation as ITACBS
    """
    # The coordinates are already in (x, y) format from YAML
    # The obstacles are stored as Location(x, y) in the map_reader
    start_pos = start
    goal_pos = goal
    
    # Check bounds
    if (start_pos[0] < 0 or start_pos[0] >= map_reader.row_number or
        start_pos[1] < 0 or start_pos[1] >= map_reader.col_number or
        goal_pos[0] < 0 or goal_pos[0] >= map_reader.row_number or
        goal_pos[1] < 0 or goal_pos[1] >= map_reader.col_number):
        return None
    
    # Check if start or goal is an obstacle
    if (Location(start_pos[0], start_pos[1]) in map_reader.obstacles or
        Location(goal_pos[0], goal_pos[1]) in map_reader.obstacles):
        return None
    
    # A* algorithm
    def heuristic(pos1, pos2):
        return abs(pos1[0] - pos2[0]) + abs(pos1[1] - pos2[1])  # Manhattan distance
    
    def get_neighbors(pos):
        x, y = pos
        neighbors = []
        for dx, dy in [(0, 1), (1, 0), (0, -1), (-1, 0)]:  # 4-connected
            new_x, new_y = x + dx, y + dy
            if (0 <= new_x < map_reader.row_number and 
                0 <= new_y < map_reader.col_number and
                Location(new_x, new_y) not in map_reader.obstacles):
                neighbors.append((new_x, new_y))
        return neighbors
    
    # A* search
    open_set = [(0, start_pos)]
    came_from = {}
    g_score = {start_pos: 0}
    f_score = {start_pos: heuristic(start_pos, goal_pos)}
    
    while open_set:
        current = heapq.heappop(open_set)[1]
        
        if current == goal_pos:
            # Reconstruct path
            path = []
            while current in came_from:
                path.append(current)
                current = came_from[current]
            path.append(start_pos)
            path.reverse()
            
            return path  # Already in (x, y) format
        
        for neighbor in get_neighbors(current):
            tentative_g = g_score[current] + 1
            
            if neighbor not in g_score or tentative_g < g_score[neighbor]:
                came_from[neighbor] = current
                g_score[neighbor] = tentative_g
                f_score[neighbor] = tentative_g + heuristic(neighbor, goal_pos)
                heapq.heappush(open_set, (f_score[neighbor], neighbor))
    
    return None  # No path found


def calculate_path_distance(start: Tuple[int, int], 
                          goal: Tuple[int, int], 
                          map_reader: ITACBSMapReader) -> float:
    """Calculate actual path distance using A*"""
    path = a_star_pathfinding(start, goal, map_reader)
    if path:
        return len(path) - 1  # Number of steps
    else:
        return float('inf')  # Unreachable


def enhanced_distance_based_assignment(agents: List[Agent], 
                                     goals: List[Tuple[int, int]], 
                                     map_reader: ITACBSMapReader) -> Dict[int, Tuple[int, int]]:
    """
    Enhanced assignment that handles blocked robots and insufficient goals
    """
    assignments = {}
    used_goals = set()
    
    print(f"  Running A* distance-based assignment for {len(agents)} robots and {len(goals)} goals...")
    
    # Step 1: Calculate all distances (including unreachable)
    distances = {}
    reachable_agents = []
    
    for i, agent in enumerate(agents):
        distances[i] = {}
        has_reachable_goal = False
        
        for goal in goals:
            if goal not in used_goals:
                distance = calculate_path_distance(agent.start, goal, map_reader)
                distances[i][goal] = distance
                if distance != float('inf'):
                    has_reachable_goal = True
        
        if has_reachable_goal:
            reachable_agents.append(i)
        else:
            # Robot is blocked - no path to any goal
            print(f"    {agents[i].name}: BLOCKED - no valid path to any goal, staying in place")
            assignments[i] = agent.start  # Stay in place
            # Don't add to reachable_agents
    
    # Step 2: Assign goals to reachable robots only
    if reachable_agents:
        # Sort by shortest available distance
        agent_priorities = []
        for agent_id in reachable_agents:
            available_distances = [
                distances[agent_id][goal] for goal in goals 
                if goal not in used_goals and distances[agent_id][goal] != float('inf')
            ]
            if available_distances:
                min_distance = min(available_distances)
                agent_priorities.append((min_distance, agent_id))
        
        agent_priorities.sort()  # Closest agents first
        
        # Assign goals greedily
        for _, agent_id in agent_priorities:
            best_goal = None
            best_distance = float('inf')
            
            for goal in goals:
                if goal not in used_goals:
                    distance = distances[agent_id][goal]
                    if distance < best_distance:
                        best_goal = goal
                        best_distance = distance
            
            if best_goal is not None:
                assignments[agent_id] = best_goal
                used_goals.add(best_goal)
                print(f"    {agents[agent_id].name}: assigned goal {best_goal} (distance: {best_distance})")
    
    # Step 3: Handle remaining robots without goals
    for i, agent in enumerate(agents):
        if i not in assignments:
            assignments[i] = agent.start
            print(f"    {agent.name}: no goals available, staying in place")
    
    # Step 4: Summary
    assigned_count = sum(1 for i in range(len(agents)) if assignments[i] != agents[i].start)
    blocked_count = len(agents) - assigned_count
    print(f"    Summary: {assigned_count} robots assigned goals, {blocked_count} robots staying in place")
    
    return assignments


class ITACBSController:
    """Interactive controller for ITACBS lifelong operation"""
    
    def __init__(self, yaml_file: str, output_file: str, itacbs_executable: str = "build/ITACBS_remake"):
        self.yaml_file = yaml_file
        self.output_file = output_file
        self.itacbs_executable = itacbs_executable
        self.reader = ITACBSMapReader()
        self.current_agent_positions = {}  # Track current robot positions
        self.run_number = 0
# Removed temp_files tracking - using global cleanup instead
        
        # Load initial map and agent data
        if not self.reader.read_yaml_file(yaml_file):
            raise ValueError(f"Failed to parse YAML file: {yaml_file}")
        
        # Initialize robot positions to start positions
        for i, agent in enumerate(self.reader.agents):
            self.current_agent_positions[i] = agent.start
        
        print(f"✓ Successfully loaded map and agents from: {yaml_file}")
        print(f"✓ Output will be written to: {output_file}")
        print(f"✓ ITACBS executable: {itacbs_executable}")
    
    def print_map_and_robots(self):
        """Print the current map with robot positions"""
        print(f"\n=== Current Map and Robot Status ===")
        
        # Print map information
        info = self.reader.get_map_info()
        print(f"Map: {info['dimensions'][0]}x{info['dimensions'][1]}")
        print(f"Obstacles: {info['obstacle_count']}")
        print(f"Start Positions (c): {info['start_positions_count']}")
        print(f"Total Agents: {info['agent_count']}")
        print(f"Unique Goals: {info['unique_goals']}")
        
        # Create map grid with current robot positions
        grid = [['.' for _ in range(self.reader.col_number)] for _ in range(self.reader.row_number)]
        
        # Mark obstacles
        for obstacle in self.reader.obstacles:
            grid[obstacle.x][obstacle.y] = '#'
        
        # Mark c positions from map file
        for start_pos in self.reader.start_positions:
            if 0 <= start_pos.x < self.reader.row_number and 0 <= start_pos.y < self.reader.col_number:
                grid[start_pos.x][start_pos.y] = 'C'
        
        # Mark goals with colors
        for i, agent in enumerate(self.reader.agents):
            for goal_x, goal_y in agent.potential_goals:
                if 0 <= goal_x < self.reader.row_number and 0 <= goal_y < self.reader.col_number:
                    goal_id = f'G{i}_{agent.potential_goals.index((goal_x, goal_y))}'
                    grid[goal_x][goal_y] = goal_id
        
        # Mark robot positions
        for agent_id, position in self.current_agent_positions.items():
            x, y = position
            if 0 <= x < self.reader.row_number and 0 <= y < self.reader.col_number:
                grid[x][y] = f'R{agent_id}'
        
        print(f"\nASCII Map (R# = Robot, # = Obstacle, C = Start Pos, G#_# = Goals, . = Free):")
        for row in grid:
            colored_row = []
            for cell in row:
                s = str(cell)
                if s.startswith('G'):
                    s = f"{Colors.RED}{s}{Colors.END}"
                colored_row.append(f"{s:>3}")
            print(' '.join(colored_row))
        
        print(f"\nPotential Goals:")
        for i, agent in enumerate(self.reader.agents):
            # Filter out goals that robots are currently occupying for display
            all_current_positions = set(self.current_agent_positions.values())
            available_goals = [goal for goal in agent.potential_goals if tuple(goal) not in all_current_positions]
            goals_str = ", ".join([f"({gx},{gy})" for gx, gy in available_goals])
            print(f"  {agent.name}: {goals_str}")
        
        print(f"\nRobot Status:")
        for agent_id, position in self.current_agent_positions.items():
            agent = self.reader.agents[agent_id]
            # Check if robot is at one of its goals
            at_goal = any(tuple(goal) == position for goal in agent.potential_goals)
            if at_goal:
                goal_str = "At goal"
            elif len(agent.potential_goals) == 0:
                goal_str = "No goals available"
            else:
                goal_str = "No goal assigned"
            print(f"  Robot {agent_id} ({agent.name}): Position={position}, {goal_str}")
    
    def _create_temp_input_file(self):
        """Create temporary input file with A* distance-based goal assignment"""
        self.run_number += 1
        temp_filename = f"temp_input_{self.run_number}.yaml"
        
        # Get all available goals (not currently occupied by any robot)
        all_current_positions = set(self.current_agent_positions.values())
        available_goals = []
        
        # Collect all unique goals that aren't currently occupied
        for agent in self.reader.agents:
            for goal in agent.potential_goals:
                if tuple(goal) not in all_current_positions and goal not in available_goals:
                    available_goals.append(goal)
        
        print(f"  Available goals: {available_goals}")
        
        if not available_goals:
            # No goals available - all robots stay in place
            print("  No goals available for any robot - all staying in place")
            for i, agent in enumerate(self.reader.agents):
                current_pos = self.current_agent_positions.get(i, agent.start)
                agent.potential_goals = [current_pos]
        else:
            # Use A* distance-based assignment
            current_agents = []
            for i, agent in enumerate(self.reader.agents):
                current_pos = self.current_agent_positions.get(i, agent.start)
                current_agents.append(Agent(
                    name=agent.name,
                    start=current_pos,
                    potential_goals=available_goals  # All agents can potentially reach all available goals
                ))
            
            # Run A* distance-based assignment
            assignments = enhanced_distance_based_assignment(current_agents, available_goals, self.reader)
            
            # Update each agent's potential goals based on assignment
            for i, agent in enumerate(self.reader.agents):
                assigned_goal = assignments.get(i, self.current_agent_positions.get(i, agent.start))
                agent.potential_goals = [assigned_goal]
        
        # Generate YAML content
        yaml_content = self._generate_yaml_content()
        
        # Write to temporary file
        with open(temp_filename, 'w') as f:
            f.write(yaml_content)
        
        print(f"✓ Created temporary input file: {temp_filename}")
        return temp_filename

    def _generate_yaml_content(self):
        """Generate YAML content for temp input file"""
        # Create agents section
        agents_section = []
        for i, agent in enumerate(self.reader.agents):
            current_pos = self.current_agent_positions.get(i, agent.start)
            agent_data = {
                'name': agent.name,
                'start': [current_pos[0], current_pos[1]],
                'potentialGoals': [[goal[0], goal[1]] for goal in agent.potential_goals]
            }
            agents_section.append(agent_data)
        
        # Create YAML structure
        yaml_data = {
            'agents': agents_section,
            'map': {
                'file': self.reader.map_filename
            }
        }
        
        # Generate YAML with proper format matching original files
        yaml_lines = ["agents:"]
        for i, agent in enumerate(self.reader.agents):
            current_pos = self.current_agent_positions.get(i, agent.start)
            yaml_lines.append(f"- name: {agent.name}")
            yaml_lines.append(f"  start: [{current_pos[0]}, {current_pos[1]}]")
            yaml_lines.append("  potentialGoals:")
            for goal in agent.potential_goals:
                yaml_lines.append(f"  - [{goal[0]}, {goal[1]}]")
        yaml_lines.append(f"map: map_file/{self.reader.map_filename}")
        return "\n".join(yaml_lines)

    def run_itacbs(self):
        """Run the ITACBS algorithm"""
        print(f"\n=== Running ITACBS Algorithm ===")
        
        # Check if ITACBS executable exists
        if not os.path.exists(self.itacbs_executable):
            print(f"✗ ITACBS executable not found: {self.itacbs_executable}")
            print("Please build the project first with: cd build && cmake .. && make")
            return False
        
        try:
            # Create temp input file with filtered goals
            temp_input_file = self._create_temp_input_file()
            
            # Run ITACBS with temp YAML file
            cmd = [self.itacbs_executable, "-i", temp_input_file, "-o", self.output_file]
            print(f"Running command: {' '.join(cmd)}")
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)  # 5 minute timeout
            
            if result.returncode == 0:
                print("✓ ITACBS execution completed successfully")
                print(f"✓ Results written to: {self.output_file}")
                
                # Parse output file to update robot positions
                if self._parse_output_file():
                    print("✓ Robot positions updated from output file")
                else:
                    print("⚠ Could not parse output file, robot positions not updated")
                return True
            else:
                print(f"✗ ITACBS execution failed with return code: {result.returncode}")
                print(f"Error output: {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            print("✗ ITACBS execution timed out (5 minutes)")
            return False
        except Exception as e:
            print(f"✗ Error running ITACBS: {e}")
            return False
    
    def _parse_output_file(self):
        """Parse ITACBS output file to update robot positions"""
        try:
            with open(self.output_file, 'r') as file:
                output_data = yaml.safe_load(file)
            
            if 'schedule' not in output_data:
                print("⚠ No schedule found in output file")
                return False
            
            # Update robot positions from the last step of each agent's path
            for agent_name, path in output_data['schedule'].items():
                if path and len(path) > 0:
                    # Get the last position in the path (final destination)
                    final_step = path[-1]
                    x, y = final_step['x'], final_step['y']
                    
                    # Find agent ID from name
                    agent_id = None
                    for i, agent in enumerate(self.reader.agents):
                        if agent.name == agent_name:
                            agent_id = i
                            break
                    
                    if agent_id is not None:
                        self.current_agent_positions[agent_id] = (x, y)
                        print(f"  {agent_name}: moved to ({x}, {y})")
            
            return True
            
        except Exception as e:
            print(f"✗ Error parsing output file: {e}")
            return False
    
    def cleanup_temp_files(self):
        """Clean up old temporary input files"""
        import glob
        import os
        temp_files = glob.glob("temp_input_*.yaml")
        for file in temp_files:
            try:
                os.remove(file)
                print(f"Cleaned up: {file}")
            except Exception as e:
                print(f"⚠ Could not remove temp file {file}: {e}")
    
    def interactive_loop(self):
        """Main interactive command loop"""
        print(f"\n=== ITACBS Lifelong Controller ===")
        print("Commands:")
        print("  print  - Print current map and robot status")
        print("  run    - Run ITACBS algorithm")
        print("  quit/Q - Exit the program")
        print("=" * 40)
        
        while True:
            try:
                command = input("\nEnter command: ").strip().lower()
                
                if command in ['quit', 'q']:
                    if os.environ.get("SKIP_TEMP_CLEANUP") != "1":
                        print("Cleaning up temporary files...")
                        self.cleanup_temp_files()
                    print("Goodbye!")
                    break
                elif command == 'print':
                    self.print_map_and_robots()
                elif command == 'run':
                    self.run_itacbs()
                elif command == '':
                    continue  # Empty command, just continue
                else:
                    print(f"Unknown command: '{command}'")
                    print("Available commands: print, run, quit/Q")
                    
            except KeyboardInterrupt:
                if os.environ.get("SKIP_TEMP_CLEANUP") != "1":
                    print("\nCleaning up temporary files...")
                    self.cleanup_temp_files()
                print("Goodbye!")
                break
            except EOFError:
                if os.environ.get("SKIP_TEMP_CLEANUP") != "1":
                    print("\nCleaning up temporary files...")
                    self.cleanup_temp_files()
                print("Goodbye!")
                break


def get_user_input():
    """Get map file and output file from user interactively"""
    import glob
    
    print("=== ITACBS Lifelong Controller Setup ===")
    print("File paths are simplified:")
    print("  - Input files: assumed to be in 'map_file/' directory")
    print("  - Output files: assumed to be in 'outputs/' directory")
    print("  - You only need to enter the filename (e.g., 'test.yaml')")
    print()
    
    # Show available map files
    map_files = glob.glob("map_file/*.yaml")
    if map_files:
        print("Available map files in map_file/ directory:")
        for i, file in enumerate(sorted(map_files), 1):
            filename = os.path.basename(file)
            print(f"  {i}. {filename}")
        print()
    
    # Get YAML file input
    while True:
        yaml_filename = input("Enter YAML file name: ").strip()
        if not yaml_filename:
            print("Please enter a filename.")
            continue
        
        # Remove quotes if user added them
        yaml_filename = yaml_filename.strip('"\'')
        
        # Add .yaml extension if not provided
        if not yaml_filename.endswith('.yaml'):
            yaml_filename += '.yaml'
        
        # Construct full path
        yaml_file = os.path.join("map_file", yaml_filename)
        
        if os.path.exists(yaml_file):
            print(f"✓ YAML file found: {yaml_file}")
            break
        else:
            print(f"✗ File not found: {yaml_file}")
            print("Please check the filename and try again.")
            continue
    
    # Get output file name
    while True:
        output_filename = input("Enter output file name: ").strip()
        if not output_filename:
            print("Please enter a filename.")
            continue
        
        # Remove quotes if user added them
        output_filename = output_filename.strip('"\'')
        
        # Add .yaml extension if not provided
        if not output_filename.endswith('.yaml'):
            output_filename += '.yaml'
        
        # Construct full path
        output_file = os.path.join("outputs", output_filename)
        
        # Create outputs directory if it doesn't exist
        if not os.path.exists("outputs"):
            try:
                os.makedirs("outputs")
                print(f"✓ Created outputs directory")
            except Exception as e:
                print(f"✗ Could not create outputs directory: {e}")
                continue
        
        print(f"✓ Output file set to: {output_file}")
        break
    
    return yaml_file, output_file


def main():
    """Main entry point with interactive setup"""
    import sys
    
    try:
        # Get user input for files
        yaml_file, output_file = get_user_input()
        
        print()
        print("=== Initializing ITACBS Controller ===")
        
        # Create and run the controller
        controller = ITACBSController(yaml_file, output_file)
        try:
            controller.interactive_loop()
        except Exception as e:
            print(f"Error: {e}")
            controller.cleanup_temp_files()
            raise
        
    except KeyboardInterrupt:
        print("\nSetup cancelled by user.")
        sys.exit(0)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
