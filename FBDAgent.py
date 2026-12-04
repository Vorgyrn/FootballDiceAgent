from __future__ import annotations
 
import math
from collections import defaultdict, Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import product, combinations_with_replacement
from typing import Any, Dict, List, Optional, Tuple
 
from Player import Player
from ResultsGrid import ResultsGrid
 
 
# --- 1. GENERIC N-DICE PROBABILITY & PREPROCESSED EPA GRID ---

_ODDS_TABLE = {}

for num in range(1,4):
    tot = 6 ** num
    for combo in combinations_with_replacement(range(1, 7), num):
        cnts = Counter(combo)
        order = math.factorial(num)
        for _c in cnts.values():
            order //= math.factorial(_c)
        _ODDS_TABLE[combo] = order / tot

def dice_combo_odds(combo):
    return _ODDS_TABLE[tuple(sorted(combo))]

def generate_dice_grid(
    num_dice: int,
    sides: int = 6,
    white_die_y: Optional[int] = None,
    crossed_sum: Optional[int] = None,
) -> Any:
    """
    Build an N-dimensional nested list of roll tuples for `num_dice` dice with
    `sides` faces, optionally pinning the first die to `white_die_y` and
    excluding tuples whose sum equals `crossed_sum`.
    """
    if num_dice <= 0 or sides <= 0:
        raise ValueError("num_dice and sides must be positive integers.")
    if white_die_y is not None and not (1 <= white_die_y <= sides):
        raise ValueError(f"white_die_y must be between 1 and {sides}.")
 
    def _build_nested(dims: int, prefix: Tuple[int, ...] = ()) -> Any:
        if dims == 1:
            items: List[Any] = []
            for face in range(1, sides + 1):
                roll_tuple = (*prefix, face)
                if crossed_sum is not None and sum(roll_tuple) == crossed_sum:
                    items.append(None)
                else:
                    items.append(roll_tuple)
            return items
        return [_build_nested(dims - 1, (*prefix, face)) for face in range(1, sides + 1)]
 
    if white_die_y is not None:
        if num_dice == 1:
            if crossed_sum is not None and white_die_y == crossed_sum:
                return [None]
            return [(white_die_y,)]
        if num_dice == 2:
            return [
                None if (crossed_sum is not None and (white_die_y + face) == crossed_sum)
                else (white_die_y, face)
                for face in range(1, sides + 1)
            ]
        return _build_nested(num_dice - 1, (white_die_y,))
 
    return _build_nested(num_dice)
 
 
def _iter_valid_roll_tuples(
    num_dice: int,
    sides: int = 6,
    white_die_y: Optional[int] = None,
    crossed_sum: Optional[int] = None,
) -> List[Tuple[int, ...]]:
    """Return all valid roll tuples for `num_dice` after applying constraints."""
    if num_dice <= 0 or sides <= 0:
        raise ValueError("num_dice and sides must be positive integers.")
    if white_die_y is not None and not (1 <= white_die_y <= sides):
        raise ValueError(f"white_die_y must be between 1 and {sides}.")
 
    if white_die_y is not None:
        if num_dice == 1:
            rolls = [(white_die_y,)]
        else:
            rolls = [
                (white_die_y, *rest)
                for rest in product(range(1, sides + 1), repeat=num_dice - 1)
            ]
    else:
        rolls = list(product(range(1, sides + 1), repeat=num_dice))
 
    if crossed_sum in rolls:
        rolls.remove(crossed_sum)
 
    if not rolls:
        raise ValueError("No valid dice outcomes remain after applying constraints.")
 
    return rolls
 
 
def preprocess_rolls(
    state: Any,
    resolve_tuple: Callable[[Any, Tuple[int, ...]], Tuple[Any, float]],
    expected_points: Callable[[Any], float],
    num_dice: int = 2,
    sides: int = 6,
    white_die_y: Optional[int] = None,
    crossed_sum: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Build a flat list of preprocessed chance outcomes for any `num_dice` (1D6, 2D6,
    3D6, or ND6) with equal renormalized probability across valid tuples.
    """
    before = expected_points(state)
    valid_rolls = _iter_valid_roll_tuples(
        num_dice=num_dice,
        sides=sides,
        white_die_y=white_die_y,
        crossed_sum=crossed_sum,
    )
    outcomes: List[Dict[str, Any]] = []
    # print("Valid Rolls:", len(valid_rolls))
    for roll_tuple in valid_rolls:
        prob = dice_combo_odds(roll_tuple)
        next_state, immediate_points = resolve_tuple(state, roll_tuple)
        epa = immediate_points + expected_points(next_state) - before
        outcomes.append({
            "dice": roll_tuple,
            "num_dice": num_dice,
            "sum": sum(roll_tuple),
            "probability": prob,
            "next_state": next_state,
            "epa": epa,
            "weighted_epa": prob * epa,
        })
 
    return outcomes
 
 
def expected_epa(outcomes: List[Dict[str, Any]]) -> float:
    """Total expected EPA across all preprocessed roll outcomes."""
    return sum(item["weighted_epa"] for item in outcomes)
 
 
def group_by_sum(outcomes: List[Dict[str, Any]]) -> Dict[int, Dict[str, float]]:
    """Aggregate roll outcomes by dice sum, preserving probability and weighted EPA."""
    grouped: Dict[int, Dict[str, float]] = defaultdict(
        lambda: {"probability": 0.0, "weighted_epa": 0.0}
    )
    for item in outcomes:
        entry = grouped[item["sum"]]
        entry["probability"] += item["probability"]
        entry["weighted_epa"] += item["weighted_epa"]
    return dict(sorted(grouped.items()))
 
 
# --- 2. GAME STATE, ACTIONS & TREE NODES ---
 
@dataclass(frozen=True)
class GameState:
    score_diff: int          # Offense points - Defense points
    down: int                # 1 to 4
    yard_line: int           # 0 (own goal) to 100 (opponent goal)
    yards_to_go: int         # Yards needed for first down
    offense_timeouts: int    # Remaining offensive TOs
    defense_timeouts: int    # Remaining defensive TOs
    blitzes_remaining: int   # Starts at 5 per game
    audibles_remaining: int  # Limited offensive resource
    possessions_left: int    # Remaining possessions/turns
 
    def in_five_yard_lane(self) -> bool:
        return self.yard_line >= 95
 
 
@dataclass(frozen=True)
class OffensiveAction:
    kind: str  # "FIELD_GOAL", "PUNT", "ROLL_1", "ROLL_2", "ROLL_3", "AUDIBLE_ROLL_1", "AUDIBLE_ROLL_2"
    white_die_y: Optional[int] = None
 
 
@dataclass(frozen=True)
class DefensiveAction:
    kind: str  # "NONE", "BLITZ_CROSS_OFF", "BLITZ_FORCE_2_FROM_3", "BLITZ_FORCE_3_FROM_1", "DEF_AUDIBLE"
    crossed_sum: Optional[int] = None
    white_die_y: Optional[int] = None
 
 
@dataclass
class TreeNode:
    node_type: str  # "MAX", "MIN", "CHANCE", "LEAF"
    state: GameState
    value: float = 0.0
    label: str = ""
    action: Optional[object] = None
    children: List["TreeNode"] = None
    roll_outcomes: Optional[List[Dict[str, Any]]] = None  # Generic ND6 outcome list
 
    def __post_init__(self) -> None:
        if self.children is None:
            self.children = []
 
 
# --- 3. INTEGRATED EXPECTIMINIMAX AGENT ---
 
class FootballDiceGameTreeAgent:
    def __init__(
        self,
        resolve_roll: Callable[[GameState, OffensiveAction, DefensiveAction, int], Tuple[GameState, float]],
        resolve_special: Callable[[GameState, OffensiveAction], Tuple[GameState, float]],
        expected_points: Callable[[GameState], float],
        sides: int = 6,
        max_depth: int = 2,
        default_cross_sum: int = 10,
        default_white_die: int = 4,
    ) -> None:
        self.resolve_roll = resolve_roll
        self.resolve_special = resolve_special
        self.expected_points = expected_points
        self.sides = sides
        self.max_depth = max_depth
        self.default_cross_sum = default_cross_sum
        self.default_white_die = default_white_die
        self.playResults = ResultsGrid()
 
    def get_offensive_actions(self, state: GameState) -> List[OffensiveAction]:
        actions: List[OffensiveAction] = [
            OffensiveAction("ROLL_2"),
            OffensiveAction("ROLL_3"),
            OffensiveAction("PUNT"),
        ]
        if state.in_five_yard_lane():
            actions.append(OffensiveAction("ROLL_1"))
        if state.yard_line <= 46:
            actions.append(OffensiveAction("FIELD_GOAL"))
        if state.audibles_remaining > 0:
            actions.append(OffensiveAction("AUDIBLE_ROLL_1", white_die_y=self.default_white_die))
            actions.append(OffensiveAction("AUDIBLE_ROLL_2", white_die_y=self.default_white_die))
        print(actions)
        return actions
 
    def get_defensive_actions(
        self, state: GameState, off_action: OffensiveAction
    ) -> List[DefensiveAction]:
        if off_action.kind in ("FIELD_GOAL", "PUNT"):
            return [DefensiveAction("NONE")]
 
        def_actions: List[DefensiveAction] = [
            DefensiveAction("NONE"),
            DefensiveAction("DEF_AUDIBLE", white_die_y=self.default_white_die),
        ]
        if state.blitzes_remaining > 0:
            def_actions.append(
                DefensiveAction("BLITZ_CROSS_OFF", crossed_sum=self.default_cross_sum)
            )
            if off_action.kind == "ROLL_3" and not state.in_five_yard_lane():
                def_actions.append(DefensiveAction("BLITZ_FORCE_2_FROM_3"))
            if off_action.kind == "ROLL_1" and state.in_five_yard_lane():
                def_actions.append(DefensiveAction("BLITZ_FORCE_3_FROM_1"))
        print(def_actions)
        return def_actions
 
    def _effective_roll_spec(
        self,
        state: GameState,
        off_action: OffensiveAction,
        def_action: DefensiveAction,
        depth: int,
    ) -> Tuple[int, Optional[int], Optional[int]]:
        white_die = off_action.white_die_y
        crossed_sum = def_action.crossed_sum if def_action.kind == "BLITZ_CROSS_OFF" else None
 
        num_dice_map = {
            "ROLL_1": 1,
            "ROLL_2": 2,
            "ROLL_3": 3,
            "AUDIBLE_ROLL_1": 1,
            "AUDIBLE_ROLL_2": 2,
        }
        num_dice = num_dice_map.get(off_action.kind, 2)
 
        if def_action.kind == "BLITZ_FORCE_2_FROM_3":
            num_dice = 2
        elif def_action.kind == "BLITZ_FORCE_3_FROM_1":
            num_dice = 3
        elif def_action.kind == "DEF_AUDIBLE":
            white_die = def_action.white_die_y
            ev_1, _ = self._evaluate_chance_outcomes(
                state, off_action, def_action, 1, white_die, crossed_sum, depth - 1
            )
            ev_2, _ = self._evaluate_chance_outcomes(
                state, off_action, def_action, 2, white_die, crossed_sum, depth - 1
            )
            num_dice = 1 if ev_1 >= ev_2 else 2
 
        return num_dice, white_die, crossed_sum
 
    def _apply_pre_roll_resources(
        self, state: GameState, off_action: OffensiveAction, def_action: DefensiveAction
    ) -> GameState:
        audibles = state.audibles_remaining - (
            1 if off_action.kind in ("AUDIBLE_ROLL_1", "AUDIBLE_ROLL_2") else 0
        )
        blitzes = state.blitzes_remaining - (
            1 if def_action.kind.startswith("BLITZ_") else 0
        )
        return replace(
            state,
            audibles_remaining=max(0, audibles),
            blitzes_remaining=max(0, blitzes),
        )
 
    def _score_roll_sum(
        self,
        state: GameState,
        off_action: OffensiveAction,
        def_action: DefensiveAction,
        roll_sum: int,
        num_dice: int,
        white_die: Optional[int],
        crossed_sum: Optional[int],
        depth: int,
        before_ep: float,
    ) -> float:
        next_state, imm_pts = self.resolve_roll(state, off_action, def_action, roll_sum)
        base_epa = imm_pts + self.expected_points(next_state) - before_ep
 
        if next_state.offense_timeouts > 0 and depth > 0:
            reroll_state = replace(next_state, offense_timeouts=next_state.offense_timeouts - 1)
            reroll_ev, _ = self._evaluate_chance_outcomes(
                reroll_state, off_action, def_action, num_dice, white_die, crossed_sum, depth - 1
            )
            return max(base_epa, reroll_ev)
 
        if depth > 1 and next_state.possessions_left > 0:
            return base_epa + 0.5 * self.build_tree(next_state, depth=depth - 1).value
 
        return base_epa
 
    def _evaluate_chance_outcomes(
        self,
        state: GameState,
        off_action: OffensiveAction,
        def_action: DefensiveAction,
        num_dice: int,
        white_die: Optional[int],
        crossed_sum: Optional[int],
        depth: int,
    ) -> Tuple[float, List[Dict[str, Any]]]:
        """Evaluate any N-dice roll configuration via `preprocess_rolls` with sum-level caching."""
        before_ep = self.expected_points(state)
        sum_cache: Dict[int, float] = {}
 
        def resolve_tuple(s: GameState, roll_tuple: Tuple[int, ...]) -> Tuple[GameState, float]:
            roll_sum = self.playResults.getPlayResult(roll_tuple)
            if roll_sum not in sum_cache:
                sum_cache[roll_sum] = self._score_roll_sum(
                    s, off_action, def_action, roll_sum, num_dice, white_die, crossed_sum, depth, before_ep
                )
            next_s, _ = self.resolve_roll(s, off_action, def_action, roll_sum)
            adj_imm = sum_cache[roll_sum] - (self.expected_points(next_s) - before_ep)
            return next_s, adj_imm
 
        outcomes = preprocess_rolls(
            state=state,
            resolve_tuple=resolve_tuple,
            expected_points=self.expected_points,
            num_dice=num_dice,
            sides=self.sides,
            white_die_y=white_die,
            crossed_sum=crossed_sum,
        )
        #print(len(outcomes))
        return expected_epa(outcomes), outcomes
 
    def build_tree(self, state: GameState, depth: Optional[int] = None) -> TreeNode:
        curr_depth = self.max_depth if depth is None else depth
 
        if curr_depth <= 0 or state.possessions_left <= 0:
            return TreeNode(
                node_type="LEAF",
                state=state,
                value=self.expected_points(state),
                label="Leaf",
            )
 
        root = TreeNode(node_type="MAX", state=state, label="Offense Decision")
        best_off_val = -math.inf
 
        for off_action in self.get_offensive_actions(state):
            if off_action.kind in ("FIELD_GOAL", "PUNT"):
                next_state, imm_pts = self.resolve_special(state, off_action)
                epa = imm_pts + self.expected_points(next_state) - self.expected_points(state)
                root.children.append(
                    TreeNode(
                        node_type="CHANCE",
                        state=next_state,
                        value=epa,
                        label=f"Special: {off_action.kind}",
                        action=off_action,
                    )
                )
                best_off_val = max(best_off_val, epa)
                continue
 
            min_node = TreeNode(
                node_type="MIN",
                state=state,
                label=f"Defense vs {off_action.kind}",
                action=off_action,
            )
            min_val = math.inf
 
            for def_action in self.get_defensive_actions(state, off_action):
                updated_state = self._apply_pre_roll_resources(state, off_action, def_action)
                num_dice, white_die, crossed_sum = self._effective_roll_spec(
                    updated_state, off_action, def_action, curr_depth
                )
                chance_val, outcomes = self._evaluate_chance_outcomes(
                    updated_state,
                    off_action,
                    def_action,
                    num_dice,
                    white_die,
                    crossed_sum,
                    depth=curr_depth,
                )
                min_node.children.append(
                    TreeNode(
                        node_type="CHANCE",
                        state=updated_state,
                        value=chance_val,
                        label=f"Def: {def_action.kind} ({num_dice}d)",
                        action=def_action,
                        roll_outcomes=outcomes,
                    )
                )
                min_val = min(min_val, chance_val)
 
            min_node.value = min_val
            root.children.append(min_node)
            best_off_val = max(best_off_val, min_val)
 
        root.value = best_off_val if best_off_val != -math.inf else 0.0
        return root   
            
    def choose_best_action(self, state: GameState) -> Tuple[Optional[OffensiveAction], TreeNode]:
        tree = self.build_tree(state)
        best_child: Optional[TreeNode] = None
        for child in tree.children:
            if best_child is None or child.value > best_child.value:
                best_child = child
        return (best_child.action if best_child else None), tree

    def choose_best_defensive_action(
        self,
        state: GameState,
        off_action: Optional[OffensiveAction] = None,
        depth: Optional[int] = None,
    ) -> Tuple[Optional[DefensiveAction], float]:
        curr_depth = self.max_depth if depth is None else depth
        target_off = off_action or OffensiveAction("ROLL_2")
        def_actions = self.get_defensive_actions(state, target_off)
 
        best_def: Optional[DefensiveAction] = None
        best_val = math.inf
 
        for def_action in def_actions:
            updated_state = self._apply_pre_roll_resources(state, target_off, def_action)
            num_dice, white_die, crossed_sum = self._effective_roll_spec(
                updated_state, target_off, def_action, curr_depth
            )
            chance_val, _ = self._evaluate_chance_outcomes(
                updated_state,
                target_off,
                def_action,
                num_dice,
                white_die,
                crossed_sum,
                depth=curr_depth,
            )
            if chance_val < best_val:
                best_val = chance_val
                best_def = def_action
 
        return best_def, (best_val if best_def is not None else 0.0)

def count_children(node):
    print(node.label, len(node.children), node.value)
    if len(node.children) == 0:
        return 0
    # total = 0
    # for c in node.children:
    #     total += count_children(c)
    return len(node.children) + sum(count_children(c) for c in node.children)

# 4. ----------------- Integrate tree with agent class -----------------------------------------------------------

def demo_ep(s: GameState) -> float:
    base = -2 + 8 * (s.yard_line / 100) ** 1.5
    # Later downs are worth less, all else equal.
    down_penalty = (s.down - 1) * 0.65
    # Longer distance to go is worth less, and it matters more on later downs.
    distance_penalty = (s.yards_to_go / 10) * (0.5 + 0.5 * s.down)

    return base - down_penalty - distance_penalty
    #return (s.yard_line / 100.0) * 5.0 - (s.down - 1) * 0.35

def demo_resolve_roll(
    s: GameState, off: OffensiveAction, defn: DefensiveAction, roll_sum: int
) -> Tuple[GameState, float]:
    gain = max(-5, roll_sum - 6)
    new_yard = min(100, max(0, s.yard_line + gain))
    pts = 6.0 if new_yard >= 100 else 0.0
    if gain >= s.yards_to_go:
        next_down, next_ytg = 1, min(10, 100 - new_yard)
    else:
        next_down, next_ytg = s.down + 1, max(1, s.yards_to_go - gain)

    if next_down > 4 and pts == 0.0:
        opp_state = replace(
            s, down=1, yard_line=100 - new_yard, yards_to_go=10,
            possessions_left=max(0, s.possessions_left - 1),
        )
        return opp_state, -demo_ep(opp_state)

    return replace(s, down=next_down, yard_line=new_yard, yards_to_go=next_ytg), pts

def demo_resolve_special(s: GameState, off: OffensiveAction) -> Tuple[GameState, float]:
    if off.kind == "FIELD_GOAL":
        prob = 0.75 if s.yard_line >= 65 else 0.35
        opp_state = replace(s, down=1, yard_line=80, yards_to_go=10, possessions_left=max(0, s.possessions_left - 1))
        return opp_state, (prob * 3.0) - demo_ep(opp_state)
    opp_state = replace(s, down=1, yard_line=max(20, 100 - (s.yard_line + 35)), yards_to_go=10, possessions_left=max(0, s.possessions_left - 1))
    return opp_state, -demo_ep(opp_state)


def eval_normal_roll(
    s: GameState, off: OffensiveAction, defn: DefensiveAction, roll_sum: int
) -> Tuple[GameState, float]:
    # evaluate scoring and turnovers before updating down
    if roll_sum == 100:
        return s, 7
    elif roll_sum == -100 or s.down == 4:
        opp_state = replace(
            s, down=1, yard_line=100 - s.yard_line, yards_to_go=10,
            possessions_left=max(0, s.possessions_left - 1),
        )
        return opp_state, -demo_ep(opp_state)

    new_yard = min(100, max(0, s.yard_line + roll_sum))
    if roll_sum >= s.yards_to_go:
        next_down, next_ytg = 1, min(10, 100 - new_yard)
    else:
        next_down, next_ytg = s.down + 1, max(1, s.yards_to_go - roll_sum)

    return replace(s, down=next_down, yard_line=new_yard, yards_to_go=next_ytg), 0.0


def eval_special(s: GameState, off: OffensiveAction) -> Tuple[GameState, float]:
    if off.kind == "FIELD_GOAL":
        prob = 0.75 if s.yard_line >= 65 else 0.35
        opp_state = replace(s, down=1, yard_line=80, yards_to_go=10, possessions_left=max(0, s.possessions_left - 1))
        return opp_state, (prob * 3.0)
    opp_state = replace(s, down=1, yard_line=max(20, 100 - (s.yard_line + 35)), yards_to_go=10, possessions_left=max(0, s.possessions_left - 1))
    return opp_state, -demo_ep(opp_state)

# --- 4. DEMO FUNCTIONS & AGENT PLAYER ---
 
class AgentPlayer(Player, FootballDiceGameTreeAgent):

    def __init__(
        self,
        name: str = "Agent",
        role: int = 1,
        resolve_roll=eval_normal_roll,
        resolve_special=eval_special,
        expected_points=demo_ep,
        max_depth: int = 2,
    ):
        Player.__init__(self, name=name, role=role)
        FootballDiceGameTreeAgent.__init__(
            self,
            resolve_roll=resolve_roll,
            resolve_special=resolve_special,
            expected_points=expected_points,
            max_depth=max_depth
        )

        self.FBGS = None
        self.tree = None
        self.last_gs: Optional[GameState] = None
        self.last_off_choice: Optional[OffensiveAction] = None
        self.last_def_choice: Optional[DefensiveAction] = None
        self.in_audible_follow_up: bool = False
 
    def convert_state_object(self, fb_state) -> GameState:
        off = fb_state.offense
        deff = 1 - off
        return GameState(
            score_diff=fb_state.scores[off] - fb_state.scores[deff],
            down=fb_state.down,
            yard_line=fb_state.yttd,
            yards_to_go=fb_state.ytfd,
            offense_timeouts=fb_state.time_outs[off],
            defense_timeouts=fb_state.time_outs[deff],
            blitzes_remaining=fb_state.blitzes[off],
            audibles_remaining=fb_state.audibles[off],
            possessions_left=fb_state.drives_remaining,
        )
 
    # <-- ADD THE TWO MAPPING HELPERS HERE -->

    def _map_offense_choice_to_engine(
        self, choice: Optional[OffensiveAction], available_plays: List[str]
    ) -> str:
        if choice is None:
            return available_plays[0] if available_plays else "ROLL_2"
 
        if choice.kind in ("ROLL_1", "ROLL_2", "ROLL_3"):
            if choice.kind in available_plays:
                return choice.kind
            return "ROLL_2" if "ROLL_2" in available_plays else available_plays[0]
 
        if choice.kind.startswith("AUDIBLE_"):
            if "Audible" in available_plays:
                return "Audible"

            fallback = "ROLL_1" if choice.kind.endswith("_1") else "ROLL_2"
            return fallback if fallback in available_plays else available_plays[0]
 
        if choice.kind == "FIELD_GOAL":
            fg_label = "Attempt field goal (special scoring action)"
            if fg_label in available_plays:
                return fg_label

            return "ROLL_2" if "ROLL_2" in available_plays else available_plays[0]
 
        if choice.kind == "PUNT":
            for punt_label in ("Long Punt (2 dice)", "Short Punt (1 dice)"):
                if punt_label in available_plays:
                    return punt_label

            return "ROLL_2" if "ROLL_2" in available_plays else available_plays[0]
 
        return available_plays[0] if available_plays else "ROLL_2"
 
    def _map_defense_choice_to_engine(

        self, choice: Optional[DefensiveAction], available_plays: List[str]

    ) -> str:

        if choice is None or choice.kind == "NONE":

            return "None" if "None" in available_plays else available_plays[0]
 
        mapping = {
            "DEF_AUDIBLE": "Audible",
            "BLITZ_CROSS_OFF": "Cross Out Blitz",
            "BLITZ_FORCE_2_FROM_3": "2 Dice Blitz",
            "BLITZ_FORCE_3_FROM_1": "3 Dice Blitz",
        }

        target = mapping.get(choice.kind, "None")
        return target if target in available_plays else ("None" if "None" in available_plays else available_plays[0])
 
    # <-- ENGINE HOOKS -->

    def call_play(self, state):
        self.FBGS = state
        gs = self.convert_state_object(state)
        self.last_gs = gs
        if self.role == state.offense:
            if state.offense_plays == ["Return", "Don't return"]:
                return 0
            if "Onside Kick" in state.offense_plays:
                return 0
 
            choice, self.tree = self.choose_best_action(gs)
            self.last_off_choice = choice
            if (choice is not None
                and choice.kind.startswith("AUDIBLE_")
                and "Audible" in state.offense_plays
                and not self.in_audible_follow_up
            ):
                self.in_audible_follow_up = True
                return state.offense_plays.index("Audible")
            self.in_audible_follow_up = False
            mapped_play = self._map_offense_choice_to_engine(choice, state.offense_plays)
            return state.offense_plays.index(mapped_play) if mapped_play in state.offense_plays else 0
 
        else:
            def_choice, _ = self.choose_best_defensive_action(gs)
            self.last_def_choice = def_choice
            self.tree = None
            mapped_def = self._map_defense_choice_to_engine(def_choice, state.defense_plays)
            return state.defense_plays.index(mapped_def) if mapped_def in state.defense_plays else 0
 
    def call_audible(self, state):
        if self.role == state.offense and self.last_off_choice and self.last_off_choice.white_die_y:
            return max(1, min(self.sides, self.last_off_choice.white_die_y))

        if self.role != state.offense and self.last_def_choice and self.last_def_choice.white_die_y:
            return max(1, min(self.sides, self.last_def_choice.white_die_y))

        return self.default_white_die
 
    def call_blitz(self, state, grid):
        op = state.off_play_call
        if op == "ROLL_1":
            return [self.default_white_die]
        
        if op in ("ROLL_2", "ROLL_3"):
            target_sum = (self.last_def_choice.crossed_sum if self.last_def_choice else None) or 10
            return [self.default_white_die, max(1, min(6, target_sum - self.default_white_die))]
        return None
 
    # <-- ADD call_time_out HERE -->

    def call_time_out(self, state) -> str:
        self.FBGS = state
        gs = self.convert_state_object(state)

        if gs.offense_timeouts <= 0:
            return "no"

        urgent_down = gs.down >= 3
        low_possessions = gs.possessions_left <= 2 and gs.score_diff <= 0
        scoring_range = gs.yard_line <= 15 or gs.yards_to_go <= 2
 
        if gs.down == 4 or (urgent_down and (scoring_range or low_possessions)):
            return "yes"
 
        return "no"
 

# --- 5. QUICK SMOKE TEST ---

if __name__ == "__main__":
    test_state = GameState(
        score_diff=13, down=1, yard_line=60, yards_to_go=10,
        offense_timeouts=2, defense_timeouts=2,
        blitzes_remaining=5, audibles_remaining=1, possessions_left=1,
    )
    md = 2
    agent = FootballDiceGameTreeAgent(eval_normal_roll, eval_special, demo_ep, max_depth=md)
    best_action, tree = agent.choose_best_action(test_state)
    print("\nBest action:", best_action, "| Root EV:", round(tree.value, 4))
    print(f"Children for depth = {md}: {count_children(tree)}")
    # Inspect the 6x6 grid stored on the ROLL_2 -> NONE chance node
    #choose_best_defensive_action()
    
    # for child in tree.children:
    #     if child.action == OffensiveAction("ROLL_2"):
    #         for grand_child in child.children:
    #             if grand_child.action == DefensiveAction("NONE") and grand_child.roll_outcomes:
    #                 print("6x6 grid sum(epa) matches chance value:",
    #                       round(expected_epa(grand_child.roll_outcomes), 4) == round(grand_child.value, 4))
    #                 print("Grouped by sum=7:", group_by_sum(grand_child.roll_outcomes)[7])
