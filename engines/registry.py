"""Canonical 33-Sub-Engine Arsenal Registry & Daily Child-Folder Manager."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import OUTPUT_DIR

DAILY_OUTPUT_DIR = OUTPUT_DIR / "daily"


@dataclass(frozen=True)
class EngineMeta:
    num: int
    engine_id: str      # Exact daily child-folder slug, e.g. "01_rolling_curves_tusi_couple"
    title: str
    phase: str
    pillar: str
    archetype: str      # "A" | "B" | "C"
    implemented: bool = False


ENGINE_CATALOG: tuple[EngineMeta, ...] = (
    # Phase A: Pure Math, Grids & Vector Geometry (#1-#10)
    EngineMeta(1, "01_rolling_curves_tusi_couple", "Rolling Curves: Hypocycloid / Tusi Couple", "Phase A", "Rolling Curves", "C", implemented=True),
    EngineMeta(2, "02_rolling_curves_rim_paradox", "Rolling Curves: Backward Wheel-Rim Paradox", "Phase A", "Rolling Curves", "C"),
    EngineMeta(3, "03_shape_count_chime_sweep", "Subdivided Shape-Count Chime Sweep", "Phase A", "Spatial & Locks", "C"),
    EngineMeta(4, "04_missing_pattern_tile_matrix", "Missing Pattern Tile Matrix", "Phase A", "Spatial & Locks", "A"),
    EngineMeta(5, "05_mastermind_code_vault", "Mastermind Code Vault", "Phase A", "Spatial & Locks", "C"),
    EngineMeta(6, "06_matchstick_equation_morph", "Unique-Solution Matchstick Morph", "Phase A", "Spatial & Locks", "A"),
    EngineMeta(7, "07_laser_mirror_bounce_maze", "Laser & 45° Mirror Bounce Maze", "Phase A", "Optics & Waves", "C"),
    EngineMeta(8, "08_optics_splitters_prisms", "Optics: Beam Splitters, Rotating Mirrors & RGB Prisms", "Phase A", "Optics & Waves", "C"),
    EngineMeta(9, "09_spur_gear_odd_loop_jam", "Spur Gear Train & Odd-Loop Jam", "Phase A", "Clockwork & Belts", "C"),
    EngineMeta(10, "10_belts_ratchets_planetary", "Clockwork: Crossed Belts, Ratchets & Planetary Gears", "Phase A", "Clockwork & Belts", "C"),

    # Phase B: Graph Pathfinding, Waves & Exact 1D/ODE Physics (#11-#18)
    EngineMeta(11, "11_ladder_room_shortest_path", "Ladder & Room Grid Shortest Path (BFS)", "Phase B", "Spatial & Locks", "A"),
    EngineMeta(12, "12_key_door_state_maze", "Key & Locked-Door State Maze (BFS)", "Phase B", "Spatial & Locks", "A"),
    EngineMeta(13, "13_elastic_collision_clacks", "1D Elastic Collision Counting (Clacks)", "Phase B", "Collisions", "C"),
    EngineMeta(14, "14_random_walk_markov_exits", "Random-Walk Markov Maze Exits", "Phase B", "Stochastic", "C"),
    EngineMeta(15, "15_wave_interference_ripple_tank", "Wave Interference Ripple Tank (Silent Cork)", "Phase B", "Optics & Waves", "B"),
    EngineMeta(16, "16_pendulum_peg_compound_race", "Simple vs. Peg-Shortened / Compound Pendulum", "Phase B", "Curves & Pendulums", "B"),
    EngineMeta(17, "17_forest_firebreak_automaton", "Forest Firebreak Cellular Automaton", "Phase B", "Firebreak & Granular", "A"),
    EngineMeta(18, "18_acid_water_lava_gates", "Acid / Water / Lava Cellular Gate Routing", "Phase B", "Firebreak & Granular", "A"),

    # Phase C: Connected Fluid Vessels & Hydrostatics (#19-#22)
    EngineMeta(19, "19_water_pipe_height_tree", "Glass & Pipe Height-Split Tree", "Phase C", "Fluid Vessels", "B"),
    EngineMeta(20, "20_sealed_airlock_siphon_traps", "Sealed Air-Lock & Siphon Break Traps", "Phase C", "Fluid Vessels", "B"),
    EngineMeta(21, "21_tipping_cups_narrow_vessels", "Tipping Counterweight Cups & Narrow Vessels", "Phase C", "Fluid Vessels", "B"),
    EngineMeta(22, "22_archimedes_boat_utube", "Archimedes Boat-Anchor & Two-Liquid U-Tube", "Phase C", "Fluid Vessels", "B"),

    # Phase D: Rigid-Body Dynamics & Races (#23-#27)
    EngineMeta(23, "23_slide_brachistochrone_race", "Slide & Brachistochrone Ramp Race", "Phase D", "Gravity & Drops", "B"),
    EngineMeta(24, "24_rolling_inertia_step_climber", "Solid vs. Hollow Rolling Inertia & Step-Climber", "Phase D", "Gravity & Drops", "B"),
    EngineMeta(25, "25_vertical_loop_recoil_cart", "Vertical Loop-the-Loop & Recoil-Cart Ramp", "Phase D", "Gravity & Drops", "B"),
    EngineMeta(26, "26_toggle_gate_marble_sorter", "Toggle-Gate / Flip-Flop Marble Sorter", "Phase D", "Gravity & Drops", "C"),
    EngineMeta(27, "27_compound_pulley_lifts", "Compound Pulley & Counterweight Lifts", "Phase D", "Gravity & Drops", "A"),

    # Phase E: Structural Fracture, Statics, Voxel Demolition & Pin Traps (#28-#33)
    EngineMeta(28, "28_chains_vs_struts_equilibrium", "Chains vs. Rigid Struts Equilibrium", "Phase E", "Structural & Stress", "A"),
    EngineMeta(29, "29_truss_bridge_stress_heatmap", "Truss Bridge Stress Heatmap & Moving Load", "Phase E", "Structural & Stress", "A"),
    EngineMeta(30, "30_com_overhang_tipping", "Center-of-Mass Harmonic Overhang & Tipping", "Phase E", "CoM Stacking", "A"),
    EngineMeta(31, "31_voxel_teardown_cut_collapse", "2D Teardown Voxel Cut & Collapse", "Phase E", "2D Voxel Demolition", "A"),
    EngineMeta(32, "32_pull_the_pin_chambers", "Pull-the-Pin Chamber Puzzles (Lava/Water/Gold)", "Phase E", "Firebreak & Granular", "A"),
    EngineMeta(33, "33_orbital_rendezvous_hohmann", "Orbital Rendezvous / Hohmann Intercept", "Phase E", "Orbital", "B"),
)

ENGINE_BY_ID: dict[str, EngineMeta] = {e.engine_id: e for e in ENGINE_CATALOG}


def list_engines(*, only_implemented: bool = False) -> list[EngineMeta]:
    if only_implemented:
        return [e for e in ENGINE_CATALOG if e.implemented]
    return list(ENGINE_CATALOG)


def get_engine_meta(engine_id: str) -> EngineMeta:
    if engine_id not in ENGINE_BY_ID:
        raise KeyError(f"Unknown engine_id: {engine_id!r}")
    return ENGINE_BY_ID[engine_id]


def daily_date_dir(date_str: str, daily_root: Path | None = None) -> Path:
    return Path(daily_root or DAILY_OUTPUT_DIR) / date_str


def engine_daily_dir(date_str: str, engine_id: str, daily_root: Path | None = None) -> Path:
    meta = get_engine_meta(engine_id)
    return daily_date_dir(date_str, daily_root) / meta.engine_id


def ensure_daily_engine_dirs(date_str: str, daily_root: Path | None = None) -> dict[str, Path]:
    """Create output/daily/<date>/ with child folders for all 33 engines intact."""
    root = daily_date_dir(date_str, daily_root)
    root.mkdir(parents=True, exist_ok=True)
    created: dict[str, Path] = {}
    for e in ENGINE_CATALOG:
        sub = root / e.engine_id
        sub.mkdir(parents=True, exist_ok=True)
        created[e.engine_id] = sub
    return created


def catalog_for_ui() -> list[dict[str, Any]]:
    return [
        {
            "num": e.num,
            "engine_id": e.engine_id,
            "title": e.title,
            "phase": e.phase,
            "pillar": e.pillar,
            "archetype": e.archetype,
            "implemented": e.implemented,
        }
        for e in ENGINE_CATALOG
    ]
