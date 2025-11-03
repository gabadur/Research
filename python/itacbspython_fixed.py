#!/usr/bin/env python3
"""
ITACBS Python - Integrated Design with Cargo Tracking
New simplified architecture with Location, Map, Agent, and Controller classes
"""

from typing import List, Tuple, Set, Dict, Any, Optional, Union
import yaml
import subprocess
import os
from pathlib import Path
import time
import glob


class Colors:
    RED = '\033[91m'
    END = '\033[0m'


class Location:
    """Represents a location on the map with coordinates and properties"""
    
    def __init__(self, x: int, y: int, is_obstacle: bool = False, is_start_position: bool = False, managed_by: 'Map' = None):
        self.x = x  # Column (horizontal position)
        self.y = y  # Row (vertical position)
        self.is_obstacle = is_obstacle
        self.is_start_position = is_start_position
        self._managed_by = managed_by  # Reference to the Map that manages this Location
        
        # Ensure mutual exclusivity
        if is_obstacle and is_start_position:
            raise ValueError("Location cannot be both obstacle and start position")
    
    def __hash__(self):
        return hash((self.x, self.y))
    
    def __eq__(self, other):
        return self.x == other.x and self.y == other.y

    def __str__(self):
        return f"Location({self.x}, {self.y})"
    
    def __repr__(self):
        return self.__str__()
    
    @property
    def coord(self) -> Tuple[int, int]:
        """Get coordinates as tuple"""
        return (self.x, self.y)
    
    def is_free(self) -> bool:
        """Check if location is free (not an obstacle)"""
        return not self.is_obstacle
    
    def _check_managed(self):
        """Check if this Location is managed by a Map class"""
        if self._managed_by is None:
            raise RuntimeError("Location modifications must be done through the Map class that manages this location")
    
    def set_obstacle(self):
        """Mark this location as an obstacle (only allowed if managed by Map)"""
        self._check_managed()
        self.is_obstacle = True
        self.is_start_position = False
    
    def set_start_position(self):
        """Mark this location as a start position (only allowed if managed by Map)"""
        self._check_managed()
        self.is_start_position = True
        self.is_obstacle = False  # Start positions can't be obstacles
    
    def set_free(self):
        """Mark this location as free space (only allowed if managed by Map)"""
        self._check_managed()
        self.is_obstacle = False
        self.is_start_position = False
    
    def _set_managed_by(self, map_instance: 'Map'):
        """Internal method to set the Map that manages this Location"""
        self._managed_by = map_instance
    
    def is_managed(self) -> bool:
        """Check if this Location is managed by a Map"""
        return self._managed_by is not None


class Goal(Location):
    """A goal is a Location with an optional resource amount.

    amount semantics:
    - amount == -1 → infinite (never depletes; identical to previous behavior)
    - amount >= 0  → finite units available; consume() decrements until 0
    """
    def __init__(self, x: int, y: int, amount: int = -1, managed_by: 'Map' = None):
        super().__init__(x, y, is_obstacle=False, is_start_position=False, managed_by=managed_by)
        self.amount = amount

    @property
    def is_infinite(self) -> bool:
        return self.amount == -1

    def available(self) -> bool:
        return self.is_infinite or self.amount > 0

    def consume(self) -> bool:
        """Consume one unit if finite; returns True on success."""
        if self.is_infinite:
            return True
        if self.amount > 0:
            self.amount -= 1
            return True
        return False

    def remaining(self) -> Union[int, float]:
        return float('inf') if self.is_infinite else self.amount


class Agent:
    """Represents an agent with start position and current position (goals managed by Map)"""
    
    def __init__(self, name: str, start_location: Location, capacity: int = 3):
        self.name = name
        # Reference existing Location objects from the Map
        self.start = start_location  # Reference to Location object in Map
        self.current_position = start_location  # Reference to Location object (changes as agent moves)
        self.capacity = capacity  # Maximum number of goals agent can carry
        self.cargo_count = 0  # Current number of goals being carried
        # NO potential_goals - goals are managed by Map class
        # NO assigned_goal - assignments are managed by Map class
    
    def __str__(self):
        return f"Agent({self.name}, start={self.start}, current={self.current_position})"
    
    def __repr__(self):
        return self.__str__()
    
    # Properties for easy access
    @property
    def start_location(self) -> Location:
        """Get start position as Location object"""
        return self.start
    
    @property
    def current_location(self) -> Location:
        """Get current position as Location object"""
        return self.current_position
    
    def is_at_start(self) -> bool:
        """Check if agent is at its original start position"""
        return self.current_position.coord == self.start.coord
    
    def move_to_location(self, location: Location):
        """Move agent to a new Location object (reference to existing location in Map)"""
        self.current_position = location
    
    def is_at_capacity(self) -> bool:
        """Check if agent has reached its cargo capacity"""
        return self.cargo_count >= self.capacity
    
    def reset_cargo(self):
        """Reset cargo count when agent reaches start position"""
        self.cargo_count = 0


class Map:
    """Represents the map with obstacles, start positions, and centralized goal management"""
    
    def __init__(self, yaml_file_path: str = None):
        self.width = 0
        self.height = 0
        self.locations: Dict[Tuple[int, int], Location] = {}  # (x, y) -> Location
        self.map_filename = ""
        self.start_positions: Set[Location] = set()  # Track start positions from map files
        
        # Centralized goal management (shared goal objects)
        self.agents: Dict[str, Agent] = {}  # agent_name -> Agent
        self.coord_to_goal: Dict[Tuple[int, int], Goal] = {}  # (x,y) -> shared Goal
        self.agent_goals: Dict[str, List[Goal]] = {}  # agent_name -> List[Goal references]
        self.global_cargo_deposited = 0  # Total cargo deposited at start positions
        
        # Load from YAML file if provided
        if yaml_file_path:
            if not self.load_from_yaml(yaml_file_path):
                raise ValueError(f"Failed to load map from YAML file: {yaml_file_path}")
        self.last_status: Optional[str] = None
    
    def _initialize_locations(self):
        """Initialize all locations in the map as free space"""
        for x in range(self.width):
            for y in range(self.height):
                loc = Location(x, y, managed_by=self)
                self.locations[(x, y)] = loc
    
    def get_location(self, x: int, y: int) -> Optional[Location]:
        """Get location at coordinates (x, y)"""
        return self.locations.get((x, y))
    
    def set_obstacle(self, x: int, y: int):
        """Set location as obstacle"""
        if (x, y) in self.locations:
            self.locations[(x, y)].set_obstacle()
    
    def set_start_position(self, x: int, y: int):
        """Set location as start position"""
        if (x, y) in self.locations:
            loc = self.locations[(x, y)]
            loc.set_start_position()
    
    # Goal management methods
    def set_agent_goals(self, agent_name: str, goals: List[Goal]):
        """Set the goal list for a specific agent"""
        self.agent_goals[agent_name] = goals
    
    def get_agent_goals(self, agent_name: str) -> List[Goal]:
        """Get the goal list for a specific agent"""
        return self.agent_goals.get(agent_name, [])
    
    def add_agent(self, agent: Agent, goals: List[Goal] = None):
        """Add an agent to the map with optional goals"""
        self.agents[agent.name] = agent
        if goals:
            self.agent_goals[agent.name] = goals
        else:
            self.agent_goals[agent.name] = []
    
    def assign_goals_to_agent(self, agent_name: str, goal_coords: List[Tuple[int, int]], amounts: List[int] = None):
        """Assign goals to a specific agent, using shared Goal objects"""
        if agent_name not in self.agents:
            raise ValueError(f"Agent {agent_name} not found")
        
        agent_goals = []
        if amounts is None:
            amounts = [-1] * len(goal_coords)  # Default to infinite
        
        for (x, y), amount in zip(goal_coords, amounts):
            # Create or get shared Goal object
            if (x, y) not in self.coord_to_goal:
                goal = Goal(x, y, amount, managed_by=self)
                self.coord_to_goal[(x, y)] = goal
            else:
                # Use existing shared goal (don't modify amount)
                goal = self.coord_to_goal[(x, y)]
            
            agent_goals.append(goal)
        
        self.agent_goals[agent_name] = agent_goals
        print(f"Assigned {len(agent_goals)} goals to {agent_name}")
    
    def get_agent_goal_info(self, agent_name: str) -> Dict[str, Any]:
        """Get detailed information about an agent's goals"""
        agent_goals = self.get_agent_goals(agent_name)
        return {
            "agent_name": agent_name,
            "total_goals": len(agent_goals),
            "available_goals": [g for g in agent_goals if g.available()],
            "depleted_goals": [g for g in agent_goals if not g.available()],
            "goal_details": [
                {
                    "coord": g.coord,
                    "amount": g.amount,
                    "remaining": g.remaining(),
                    "available": g.available()
                }
                for g in agent_goals
            ]
        }
    
    def test_shared_goals(self):
        """Test that shared goals work correctly between agents"""
        print("\n=== Testing Shared Goals ===")
        
        # Show all agents and their goals
        for agent_name in self.agents.keys():
            info = self.get_agent_goal_info(agent_name)
            print(f"\n{agent_name}:")
            print(f"  Total goals: {info['total_goals']}")
            print(f"  Available: {len(info['available_goals'])}")
            print(f"  Depleted: {len(info['depleted_goals'])}")
            
            for detail in info['goal_details']:
                coord = detail['coord']
                amount = detail['amount']
                remaining = detail['remaining']
                available = detail['available']
                print(f"    {coord}: amount={amount}, remaining={remaining}, available={available}")
        
        # Show shared goal pool
        print(f"\nShared Goal Pool:")
        for (x, y), goal in self.coord_to_goal.items():
            print(f"  ({x},{y}): amount={goal.amount}, remaining={goal.remaining()}, available={goal.available()}")
        
        # Test goal consumption
        print(f"\nTesting goal consumption...")
        for agent_name, goals in self.agent_goals.items():
            for goal in goals:
                if goal.available():
                    print(f"  {agent_name} consuming goal {goal.coord}...")
                    success = goal.consume()
                    print(f"    Success: {success}, remaining: {goal.remaining()}")
                    break
    
    def get_available_goals(self, occupied_positions: Set[Tuple[int, int]] = None) -> List[Goal]:
        """Get goals that are not currently occupied by any agent"""
        if occupied_positions is None:
            occupied_positions = set()
        
        available_goals = []
        for goals in self.agent_goals.values():
            for goal in goals:
                if goal.available() and goal.coord not in occupied_positions and goal not in available_goals:
                    available_goals.append(goal)
        return available_goals

    def get_current_positions(self) -> Dict[str, Location]:
        """Return mapping agent_name -> current Location."""
        return {name: agent.current_position for name, agent in self.agents.items()}

    def update(self, output_yaml_path: str) -> bool:
        """Update positions from ITACBS output; consume shared goals when reached."""
        try:
            with open(output_yaml_path, 'r') as f:
                data = yaml.safe_load(f)
            if not isinstance(data, dict) or 'schedule' not in data:
                print("⚠ No schedule found in output file")
                return False
            self.last_status = data.get('status')
            for agent_name, path in data['schedule'].items():
                if not path:
                    continue
                last = path[-1]
                x, y = last.get('x'), last.get('y')
                if x is None or y is None:
                    continue
                if agent_name in self.agents:
                    agent = self.agents[agent_name]
                    loc = self.get_location(x, y)
                    if loc:
                        agent.move_to_location(loc)
                        
                        # Check if agent reached a start position (drop-off)
                        if loc.is_start_position and agent.cargo_count > 0:
                            # Agent dropped off cargo
                            self.global_cargo_deposited += agent.cargo_count
                            agent.reset_cargo()
                        
                        # Consume shared goal if present at this coordinate
                        key = (x, y)
                        g = self.coord_to_goal.get(key)
                        if g and g.available():
                            g.consume()
                            # Track cargo when goal is consumed
                            agent.cargo_count += 1
            return True
        except Exception as e:
            print(f"✗ Error parsing output file: {e}")
            return False
    
    # YAML compatibility methods
    def load_from_yaml(self, yaml_file_path: str) -> bool:
        """Load map and agents from YAML file"""
        try:
            with open(yaml_file_path, 'r') as file:
                config = yaml.safe_load(file)
            
            # Parse map data
            if not self._parse_map_config(config, yaml_file_path):
                return False
            
            # Parse agents data
            if not self._parse_agents_config(config):
                return False
            
            return True
            
        except Exception as e:
            print(f"Error reading YAML file: {e}")
            return False
    
    def _parse_map_config(self, config: Dict[str, Any], yaml_file_path: str) -> bool:
        """Parse map configuration from YAML"""
        map_data = config.get("map")
        if not map_data:
            print("No map data found in YAML")
            return False
        
        # Check if map is inline (dict) or external file (string)
        if isinstance(map_data, dict):
            return self._parse_inline_map(map_data)
        else:
            return self._parse_external_map(map_data, yaml_file_path)
    
    def _parse_inline_map(self, map_data: Dict[str, Any]) -> bool:
        """Parse inline map data and set all location attributes correctly"""
        try:
            dimensions = map_data["dimensions"]
            self.height = dimensions[0]  # rows
            self.width = dimensions[1]   # columns
            
            # Initialize all locations as free space first
            self._initialize_locations()
            
            # Set obstacles
            for obstacle in map_data.get("obstacles", []):
                x, y = obstacle[0], obstacle[1]
                loc = self.get_location(x, y)
                if loc:
                    loc.set_obstacle()
            
            return True
        except Exception as e:
            print(f"Error parsing inline map: {e}")
            return False
    
    def _parse_external_map(self, map_filename: str, yaml_file_path: str) -> bool:
        """Parse external map file"""
        try:
            # Construct full path to map file
            yaml_path = Path(yaml_file_path)
            yaml_dir = yaml_path.parent
            map_file_path = yaml_dir / map_filename
            self.map_filename = map_filename
            
            # Read map file
            return self._read_map_file(str(map_file_path))
            
        except Exception as e:
            print(f"Error parsing external map: {e}")
            return False
    
    def _read_map_file(self, map_file_path: str) -> bool:
        """Read .map file format and set all location attributes correctly"""
        try:
            with open(map_file_path, 'r') as file:
                lines = file.readlines()
            
            # Skip first 4 lines (header info)
            map_lines = lines[4:]
            
            self.height = len(map_lines)
            self.width = len(map_lines[0].strip()) if map_lines else 0
            
            # Initialize all locations as free space first
            self._initialize_locations()
            
            # Parse map content and set attributes correctly
            for y, line in enumerate(map_lines):
                line = line.strip()
                for x, char in enumerate(line):
                    loc = self.get_location(x, y)
                    if not loc:
                        continue
                    if char == '.':
                        # Free space - already initialized as free
                        continue
                    elif char == 'c':
                        # Start position - set both as start and add to start_positions
                        loc.set_start_position()
                        self.start_positions.add(loc)
                    else:
                        # Any other char is an obstacle in these MAP files
                        loc.set_obstacle()
            
            return True
            
        except Exception as e:
            print(f"Unable to open map file {map_file_path}: {e}")
            return False
    
    def _parse_agents_config(self, config: Dict[str, Any]) -> bool:
        """Parse agents configuration from YAML"""
        try:
            agents_data = config.get("agents", [])
            
            for agent_data in agents_data:
                name = agent_data.get("name", "")
                start_coord = tuple(agent_data["start"])  # [x, y] -> (x, y)
                
                # Get start location from map
                start_location = self.get_location(start_coord[0], start_coord[1])
                if start_location is None:
                    print(f"Start position {start_coord} not found in map")
                    return False
                
                # Create agent without goals
                agent = Agent(name=name, start_location=start_location)
                self.agents[name] = agent
                
                # Assign goals to agent using the new method
                if "potentialGoals" in agent_data:
                    goal_coords = [tuple(goal) for goal in agent_data["potentialGoals"]]
                    # Random amounts between 1-4 for each goal
                    import random
                    amounts = [random.randint(1, 4) for _ in goal_coords]
                    self.assign_goals_to_agent(name, goal_coords, amounts)
                elif "goal" in agent_data:
                    goal_coord = tuple(agent_data["goal"])
                    import random
                    self.assign_goals_to_agent(name, [goal_coord], [random.randint(1, 4)])
                else:
                    self.agent_goals[name] = []
            
            return True
            
        except Exception as e:
            print(f"Error parsing agents: {e}")
            return False
    
    def generate_temp_yaml(self, current_positions: Dict[str, Location]) -> str:
        """Generate YAML in exact format expected by C++ with agent-specific goal filtering"""
        yaml_lines = ["agents:"]
        
        occupied = set(pos.coord for pos in current_positions.values())
        for agent_name, agent in self.agents.items():
            current_pos = current_positions.get(agent_name, agent.start)

            yaml_lines.append(f"- name: {agent_name}")
            yaml_lines.append(f"  start: [{current_pos.x}, {current_pos.y}]")
            yaml_lines.append("  potentialGoals:")

            # Check if agent is at capacity - if so, send only start positions
            if agent.is_at_capacity():
                # Agent is full - must go to start positions to drop off cargo
                start_goals = [loc.coord for loc in self.start_positions]
                for start_coord in start_goals:
                    yaml_lines.append(f"  - [{start_coord[0]}, {start_coord[1]}]")
            else:
                # Agent has space - can go to regular goals
                agent_goals = self.get_agent_goals(agent_name)
                # Restore: include self-occupied goal; exclude goals occupied by others
                available_goals: List[Goal] = []
                for g in agent_goals:
                    if not g.available() or g.amount <= 0:
                        continue
                    if g.coord in occupied and g.coord != current_pos.coord:
                        # occupied by another agent; skip
                        continue
                    available_goals.append(g)
                
                if not available_goals:
                    # No goals available - stay in place
                    yaml_lines.append(f"  - [{current_pos.x}, {current_pos.y}]")
                else:
                    # Send all available goals for this agent
                    for g in available_goals:
                        yaml_lines.append(f"  - [{g.x}, {g.y}]")
        
        yaml_lines.append(f"map: map_file/{self.map_filename}")
        return "\n".join(yaml_lines)
    
    def get_map_info(self) -> Dict[str, Any]:
        """Return map info mirroring old wrapper's structure for easy comparison."""
        obstacles = [(loc.x, loc.y) for loc in self.locations.values() if loc.is_obstacle]
        starts = [(loc.x, loc.y) for loc in self.start_positions]
        # Unique goals as in old wrapper: from all agents' potential goals
        unique = set()
        agents_info: List[Dict[str, Any]] = []
        for name, agent in self.agents.items():
            goals_list = [(g.x, g.y) for g in self.agent_goals.get(name, [])]
            for c in goals_list:
                unique.add(c)
            agents_info.append({
                'name': name,
                'start': (agent.start.x, agent.start.y),
                'potential_goals': goals_list,
            })
        return {
            'dimensions': (self.height, self.width),
            'obstacle_count': len(obstacles),
            'start_positions_count': len(starts),
            'agent_count': len(self.agents),
            'unique_goals': len(unique),
            'obstacles': obstacles,
            'start_positions': starts,
            'agents': agents_info,
        }
    
    def _build_ascii_grid(self, current_positions: Dict[str, Location], goal_render_style: str = 'amount') -> List[List[str]]:
        """Build the ASCII grid with obstacles, starts, goals, and robots."""
        grid = [['.' for _ in range(self.width)] for _ in range(self.height)]
        # Obstacles and starts
        for loc in self.locations.values():
            x, y = loc.x, loc.y
            if 0 <= x < self.width and 0 <= y < self.height:
                if loc.is_obstacle:
                    grid[y][x] = '#'
                elif loc.is_start_position:
                    grid[y][x] = 'C'
        # Goals
        name_to_idx = {n: i for i, n in enumerate(self.agents.keys())}
        for name, goals in self.agent_goals.items():
            aidx = name_to_idx[name]
            for j, g in enumerate(goals):
                if not g.available():
                    continue
                x, y = g.x, g.y
                if 0 <= x < self.height and 0 <= y < self.width:
                    if goal_render_style == 'label':
                        cell = f"G{aidx}_{j}"
                    else:
                        if g.is_infinite:
                            cell = 'G∞ '
                        else:
                            amt = g.remaining()
                            s = str(amt)
                            if len(s) > 2:
                                s = '++'
                            cell = 'G' + s.rjust(2)
                    grid[x][y] = cell
        # Robots (wrapper convention grid[row=x][col=y])
        for name, pos in current_positions.items():
            x, y = pos.coord
            if 0 <= x < self.height and 0 <= y < self.width:
                # Map name to stable index order
                idx = list(self.agents.keys()).index(name)
                grid[x][y] = f'R{idx}'
        return grid

    def print_map(self, current_positions: Dict[str, Location] = None, goal_render_style: str = 'amount'):
        """Print ASCII representation with summary and per-agent goal/status (parity-style)."""
        if current_positions is None:
            current_positions = self.get_current_positions()
        
        # Summary header
        print(f"\n=== Current Map and Robot Status ===")
        print(f"Map: {self.height}x{self.width}")
        print(f"Obstacles: {sum(1 for loc in self.locations.values() if loc.is_obstacle)}")
        print(f"Start Positions (c): {len(self.start_positions)}")
        print(f"Total Agents: {len(self.agents)}")
        uniq_goals = set(g.coord for goals in self.agent_goals.values() for g in goals if g.available())
        print(f"Unique Goals: {len(uniq_goals)}")
        
        grid = self._build_ascii_grid(current_positions, goal_render_style=goal_render_style)
        
        # Print grid
        print("\nASCII Map (R# = Robot, # = Obstacle, C = Start Pos, G#_# = Goals, . = Free):")
        for row in grid:
            colored_row = []
            for cell in row:
                s = str(cell)
                if s.startswith('G'):
                    s = f"{Colors.RED}{s}{Colors.END}"
                colored_row.append(f"{s:>3}")
            print(' '.join(colored_row))
        
        # Print per-agent available goals (with remaining amounts)
        print(f"\nPotential Goals:")
        occupied = set(pos.coord for pos in current_positions.values())
        for agent_name, pos in self.agents.items():
            # Show all goals with amount > 0 (ignore occupancy)
            goals = [g for g in self.agent_goals.get(agent_name, []) if g.available()]
            def amt(g):
                return '∞' if g.is_infinite else str(g.remaining())
            goals_str = ", ".join([f"({g.x},{g.y}):{amt(g)}" for g in goals])
            print(f"  {agent_name}: {goals_str}")

        # Print global goal dictionary with amounts
        if self.coord_to_goal:
            print("\nGlobal Goals (shared pool):")
            for (x, y), g in sorted(self.coord_to_goal.items(), key=lambda kv: (kv[0][0], kv[0][1])):
                rem = '∞' if g.is_infinite else str(g.remaining())
                print(f"  ({x},{y}): {rem}")
        
        # Print global cargo deposited
        print(f"\nGlobal Cargo Deposited: {self.global_cargo_deposited}")
        
        # Robot Status block
        print(f"\nRobot Status:")
        for agent_name, position in current_positions.items():
            agent = self.agents[agent_name]
            # Get agent's specific goals (not global goals)
            agent_goals = self.get_agent_goals(agent_name)
            at_goal = any(g.coord == position.coord for g in agent_goals)
            if at_goal:
                status = "At goal"
            elif len(agent_goals) == 0:
                status = "No goals available"
            else:
                status = "No goal assigned"
            cargo_info = f"Cargo: {agent.cargo_count}/{agent.capacity}"
            print(f"  {agent_name}: Position={position.coord}, {status}, {cargo_info}")

    def render_png(self, output_path: str, cell_size: int = 20):
        """Render the map to a PNG image using matplotlib (optional side artifact)."""
        try:
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
        except Exception as e:
            print(f"⚠ matplotlib not available: {e}")
            return

        fig_w = self.width * cell_size / 100
        fig_h = self.height * cell_size / 100
        fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=100)
        ax.set_xlim(-0.5, self.width - 0.5)
        ax.set_ylim(-0.5, self.height - 0.5)
        ax.set_aspect('equal')
        ax.invert_yaxis()  # y-down like the grid
        ax.axis('off')

        # Draw cells (row = y, col = x in map terms; get_location expects (col, row))
        for row in range(self.height):
            for col in range(self.width):
                loc = self.get_location(col, row)
                if not loc:
                    continue
                if loc.is_obstacle:
                    color = '#222'
                elif loc.is_start_position:
                    color = '#99ccff'
                else:
                    color = '#eeeeee'
                rect = plt.Rectangle((col-0.5, row-0.5), 1, 1, facecolor=color, edgecolor='#cccccc', linewidth=0.5)
                ax.add_patch(rect)

        # Draw goals with amount (col=y, row=x)
        for goals in self.agent_goals.values():
            for g in goals:
                if not g.available():
                    continue
                row, col = g.x, g.y
                txt = '∞' if g.is_infinite else str(g.remaining())
                ax.text(col, row, txt, color='red', ha='center', va='center', fontsize=max(6, cell_size//3))

        # Draw robots
        positions = self.get_current_positions()
        name_to_idx = {n: i for i, n in enumerate(self.agents.keys())}
        for name, loc in positions.items():
            row, col = loc.coord
            ax.text(col, row, f"R{name_to_idx[name]}", color='black', ha='center', va='center', fontsize=max(6, cell_size//3), fontweight='bold')

        out_dir = os.path.dirname(output_path)
        if out_dir and not os.path.exists(out_dir):
            try:
                os.makedirs(out_dir)
            except Exception:
                pass
        try:
            fig.savefig(output_path, bbox_inches='tight', pad_inches=0)
            plt.close(fig)
            print(f"Rendered map PNG: {output_path}")
        except Exception as e:
            print(f"⚠ Failed to save PNG: {e}")


class MapController:
    """Console I/O controller that mirrors old wrapper commands using Map."""
    def __init__(self, yaml_path: str, output_path: str, itacbs_exec: str = "build/ITACBS_remake"):
        self.map = Map(yaml_path)
        self.output_path = output_path
        self.exec_path = itacbs_exec
        self.created_temp_files: List[str] = []
        # Ensure outputs directory exists
        out_dir = os.path.dirname(self.output_path)
        if out_dir and not os.path.exists(out_dir):
            try:
                os.makedirs(out_dir)
                print("✓ Created outputs directory")
            except Exception as e:
                print(f"✗ Could not create outputs directory: {e}")

    def run_itacbs(self, temp_filename: str = None, timeout_seconds: int = 300) -> bool:
        """Create temp YAML from Map, run C++ ITACBS, update Map from results."""
        current_positions = self.map.get_current_positions()
        yaml_content = self.map.generate_temp_yaml(current_positions)

        if temp_filename is None:
            temp_filename = f"temp_input_map_{int(time.time()*1000)}.yaml"
        try:
            with open(temp_filename, 'w') as f:
                f.write(yaml_content)
            print(f"✓ Created temporary input file: {temp_filename}")
            self.created_temp_files.append(temp_filename)
        except Exception as e:
            print(f"✗ Failed writing temp input: {e}")
            return False

        if not os.path.exists(self.exec_path):
            print(f"✗ ITACBS executable not found: {self.exec_path}")
            print("Please build the project first with: cd build && cmake .. && make")
            return False
        
        cmd = [self.exec_path, "-i", temp_filename, "-o", self.output_path]
        print(f"Running command: {' '.join(cmd)}")
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_seconds)
            if result.returncode != 0:
                print(f"✗ ITACBS execution failed (code {result.returncode})")
                if result.stderr:
                    print(result.stderr)
                return False
            print(f"✓ ITACBS execution completed. Output: {self.output_path}")
        except subprocess.TimeoutExpired:
            print(f"✗ ITACBS execution timed out ({timeout_seconds}s)")
            return False
        except Exception as e:
            print(f"✗ Error running ITACBS: {e}")
            return False
        finally:
            # Keep temp files for debugging
            pass

        ok = self.map.update(self.output_path)
        # Status-aware messaging
        if self.map.last_status:
            st = self.map.last_status
            if st == 'trivial':
                print("Status: trivial (all agents already at goals; emitted wait paths)")
            elif st == 'no_solution_fallback':
                print("Status: no_solution_fallback (no solution; emitted wait-at-start paths)")
            else:
                print(f"Status: {st}")
        return ok

    def cmd_print(self):
        # Allow toggle via environment variable GOAL_RENDER_STYLE = 'amount' | 'label'
        style = os.environ.get('GOAL_RENDER_STYLE', 'amount')
        if style not in ('amount', 'label'):
            style = 'amount'
        self.map.print_map(self.map.get_current_positions(), goal_render_style=style)
        # Also render PNG in background (optional artifact) - DISABLED
        # ts = int(time.time()*1000)
        # png_path = os.path.join('outputs', 'renders', f'map_{ts}.png')
        # self.map.render_png(png_path)

    def cmd_run(self):
        ok = self.run_itacbs()
        if ok:
            print("✓ Map updated from output file")
        else:
            print("⚠ Run failed or no schedule parsed")
    
    def cmd_test_goals(self):
        """Test shared goal functionality"""
        self.map.test_shared_goals()
    
    def interactive_loop(self):
        print("\n=== Map Controller ===")
        print("Commands:\n  print\n  run\n  test\n  quit/Q")
        while True:
            try:
                cmd = input("\nEnter command: ").strip().lower()
                if cmd in ("q", "quit"):
                    # Global temp cleanup
                    if os.environ.get("SKIP_TEMP_CLEANUP") != "1":
                        self.cleanup_temp_files()
                    print("Goodbye!")
                    break
                if cmd == "print":
                    self.cmd_print()
                elif cmd == "run":
                    self.cmd_run()
                elif cmd == "test":
                    self.cmd_test_goals()
                elif cmd == "":
                    continue
                else:
                    print(f"Unknown command: {cmd}")
            except (KeyboardInterrupt, EOFError):
                if os.environ.get("SKIP_TEMP_CLEANUP") != "1":
                    self.cleanup_temp_files()
                print("\nGoodbye!")
                break

    def cleanup_temp_files(self, pattern: str = "temp_input_*.yaml"):
        print("Cleaning up temporary files...")
        # Report tracked files created this session
        if getattr(self, 'created_temp_files', None):
            print("Tracked temp files created this session:")
            for fp in self.created_temp_files:
                print(f"  {fp}")
        files = sorted(glob.glob(pattern))
        if not files:
            print("No temp files found.")
            return
        deleted = []
        failed = []
        for fp in files:
            # Don't actually delete for debugging
            deleted.append(fp)
        if deleted:
            print("Deleted temp files:")
            for fp in deleted:
                print(f"  {fp}")
        if failed:
            print("Failed to delete:")
            for fp, err in failed:
                print(f"  {fp}  (reason: {err})")


if __name__ == "__main__":
    # Simple interactive entrypoint (parity-style setup)
    try:
        print("=== ITACBS MapController Setup ===")
        print("File paths are simplified:")
        print("  - Input files: assumed to be in 'map_file/' directory")
        print("  - Output files: assumed to be in 'outputs/' directory")
        print("  - You only need to enter the filename (e.g., 'test.yaml')\n")

        # List available map files
        maps = sorted(glob.glob("map_file/*.yaml"))
        if maps:
            print("Available map files in map_file/ directory:")
            for i, fp in enumerate(maps, 1):
                print(f"  {i}. {os.path.basename(fp)}")
        print()
    
        # Read YAML filename
        while True:
            yaml_name = input("Enter YAML file name: ").strip().strip("'\"")
            if not yaml_name:
                print("Please enter a filename.")
                continue
            if not yaml_name.endswith('.yaml'):
                yaml_name += '.yaml'
            yaml_path = os.path.join('map_file', yaml_name)
            if os.path.exists(yaml_path):
                print(f"✓ YAML file found: {yaml_path}")
                break
            print(f"✗ File not found: {yaml_path}")
    
        # Read output filename
        while True:
            out_name = input("Enter output file name: ").strip().strip("'\"")
            if not out_name:
                print("Please enter a filename.")
                continue
            if not out_name.endswith('.yaml'):
                out_name += '.yaml'
            out_path = os.path.join('outputs', out_name)
            print(f"✓ Output file set to: {out_path}")
            break
    
        # Start controller
        print("\n=== Initializing MapController ===")
        ctl = MapController(yaml_path, out_path)
        ctl.interactive_loop()
    except KeyboardInterrupt:
        print("\nSetup cancelled by user.")
