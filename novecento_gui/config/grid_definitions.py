"""
grid_definitions.py
===================

Electrode grid catalogue. Every grid has a name (the one saved in the
``gridname`` variable of the output file), a number of channels and, when
known, the channel map (row x column matrix of channel numbers, 1-based) that
allows reconstructing the spatial distribution of the electrodes.

The maps are transcribed from the authors' Matlab function
``fcn_get_n_grids_v02.m``. To add a grid, append a GridDefinition to
GRID_CATALOGUE below.

Used by
-------
* gui/setup_tab.py            -> fills the "Grid" combo box of each probe,
                                 filtered by the number of channels of the probe
* gui/evoked_potentials_tab.py -> shows the channel map as a tooltip so the
                                 user can pick channels for virtual bipolar signals
* data/data_saver.py          -> the grid name is written into ``gridname``
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class GridDefinition:
    """One electrode grid / electrode type.

    Attributes
    ----------
    name : str
        Name stored in the output file (e.g. 'GR08MM1305').
    n_channels : int
        Number of recorded channels (64 for 13x5 grids with an empty corner).
    channel_map : tuple | None
        Rows x columns of channel numbers (1-based). None when unknown.
    inter_electrode_distance_mm : float
        IED, informative only.
    description : str
        Short text shown in the GUI.
    """
    name: str
    n_channels: int
    channel_map: tuple | None = None
    inter_electrode_distance_mm: float = 0.0
    description: str = ""
    aliases: tuple = field(default_factory=tuple)

    def map_as_array(self) -> np.ndarray | None:
        """Return the channel map as a 2-D numpy array (or None)."""
        return None if self.channel_map is None else np.array(self.channel_map, dtype=int)


def _column_map(n: int) -> tuple:
    """Helper: linear electrode array 1..n as a single column map."""
    return tuple((i,) for i in range(1, n + 1))


# --- Channel maps copied from fcn_get_n_grids_v02.m ------------------------
_MAP_GR_1305 = (
    (1, 25, 26, 51, 52), (1, 24, 27, 50, 53), (2, 23, 28, 49, 54), (3, 22, 29, 48, 55),
    (4, 21, 30, 47, 56), (5, 20, 31, 46, 57), (6, 19, 32, 45, 58), (7, 18, 33, 44, 59),
    (8, 17, 34, 43, 60), (9, 16, 35, 42, 61), (10, 15, 36, 41, 62), (11, 14, 37, 40, 63),
    (12, 13, 38, 39, 64),
)
_MAP_ELSCH064NM2 = (
    (1, 1, 2, 3, 4), (16, 8, 7, 6, 5), (15, 14, 13, 12, 11), (19, 18, 17, 9, 10),
    (20, 21, 22, 23, 24), (28, 29, 30, 31, 32), (25, 26, 27, 33, 34), (35, 36, 37, 38, 39),
    (45, 46, 47, 48, 40), (44, 43, 42, 41, 49), (54, 53, 52, 51, 50), (55, 56, 64, 63, 62),
    (57, 58, 59, 60, 61),
)
_MAP_GR10MM0808 = tuple(tuple(col * 8 + (8 - row) for col in range(8)) for row in range(8))
_MAP_GR04MM3208 = (
    (53, 52, 51, 50), (62, 42, 43, 44), (54, 49, 46, 47), (55, 41, 45, 46),
    (64, 48, 40, 39), (57, 38, 37, 36), (63, 35, 30, 31), (58, 59, 32, 24),
    (60, 61, 29, 34), (33, 25, 23, 22), (27, 28, 21, 20), (26, 3, 19, 18),
    (1, 2, 17, 9), (16, 15, 4, 14), (5, 6, 11, 10), (7, 8, 13, 12),
)
_MAP_GR04MM2610A = (
    (62, 53, 52, 51, 50), (54, 49, 42, 43, 44), (55, 41, 45, 46, 47), (56, 64, 48, 40, 39),
    (63, 57, 38, 37, 36), (58, 59, 35, 30, 31), (60, 61, 29, 32, 24), (34, 33, 25, 23, 22),
    (26, 27, 28, 21, 20), (1, 2, 3, 19, 18), (4, 16, 15, 17, 9), (14, 5, 6, 11, 10),
    (14, 7, 8, 13, 12),
)
_MAP_GR04MM2610B = (
    (54, 50, 42, 40, 43), (64, 53, 52, 45, 44), (62, 63, 51, 47, 46), (60, 61, 55, 41, 48),
    (57, 58, 56, 49, 35), (2, 1, 59, 37, 36), (4, 3, 34, 39, 38), (6, 5, 26, 25, 33),
    (8, 7, 29, 28, 27), (16, 15, 14, 11, 30), (12, 13, 31, 32, 23), (17, 19, 22, 21, 24),
    (10, 9, 18, 20, 24),
)
_MAP_GR04MM2610C = (
    (53, 63, 62, 64, 52), (53, 55, 54, 50, 51), (56, 61, 42, 41, 49), (57, 58, 45, 44, 43),
    (59, 60, 48, 47, 46), (33, 34, 38, 39, 40), (2, 1, 25, 36, 37), (3, 15, 27, 26, 35),
    (4, 24, 32, 31, 28), (16, 21, 22, 23, 29), (8, 18, 19, 20, 30), (6, 7, 10, 9, 17),
    (14, 5, 13, 12, 11),
)
_MAP_GR04MM2610D = (
    (49, 47, 40, 48, 43), (52, 42, 41, 33, 43), (53, 50, 51, 44, 34), (54, 55, 39, 45, 46),
    (56, 64, 35, 36, 38), (63, 62, 26, 37, 27), (61, 60, 28, 29, 31), (59, 58, 19, 30, 32),
    (57, 1, 4, 20, 21), (2, 3, 16, 22, 23), (5, 6, 11, 24, 25), (7, 15, 12, 17, 18),
    (8, 14, 13, 9, 10),
)
_MAP_GR04MM2605A = (
    (64, 63, 62, 61, 60), (59, 58, 57, 56, 55), (54, 53, 52, 51, 50), (49, 48, 47, 46, 45),
    (44, 43, 42, 41, 40), (39, 38, 37, 36, 35), (34, 33, 32, 31, 30), (29, 28, 27, 26, 25),
    (24, 23, 22, 21, 20), (19, 18, 17, 16, 15), (14, 13, 12, 11, 10), (9, 8, 7, 6, 5),
    (4, 3, 2, 1, 1),
)
_MAP_GR04MM2605B = (
    (64, 63, 62, 61, 64), (60, 59, 58, 57, 56), (55, 54, 53, 52, 51), (50, 49, 48, 47, 46),
    (45, 44, 43, 42, 41), (40, 39, 38, 37, 36), (35, 34, 33, 32, 31), (30, 29, 28, 27, 26),
    (25, 24, 23, 22, 21), (20, 19, 18, 17, 16), (15, 14, 13, 12, 11), (10, 9, 8, 7, 6),
    (5, 4, 3, 2, 1),
)
_MAP_8x4_COLUMNWISE = tuple(tuple(r + 1 + 8 * c for c in range(4)) for r in range(8))
_MAP_HD04MM1606 = tuple(tuple(r + 1 + 16 * c for c in range(6)) for r in range(16))
_MAP_CSIC08MM0802 = tuple(tuple(r + 1 + 8 * c for c in range(2)) for r in range(8))
_MAP_CSIC08MM0804 = (
    (21, 29, 16, 8), (22, 30, 15, 7), (23, 31, 14, 5), (24, 32, 13, 6),
    (25, 20, 12, 4), (26, 19, 11, 3), (27, 18, 10, 2), (28, 17, 9, 1),
)
_MAP_HD08_CSIC_HD08 = tuple(
    (41 + r, 49 + r, 57 + r, 65 + r, 33 + r, 1 + r, 9 + r, 17 + r, 25 + r) for r in range(8)
)

# --- The catalogue ----------------------------------------------------------
GRID_CATALOGUE: tuple[GridDefinition, ...] = (
    # 64-channel grids
    GridDefinition("GR04MM1305", 64, _MAP_GR_1305, 4, "13x5 grid, 4 mm IED"),
    GridDefinition("GR08MM1305", 64, _MAP_GR_1305, 8, "13x5 grid, 8 mm IED"),
    GridDefinition("ELSCH064NM2", 64, _MAP_ELSCH064NM2, 8, "13x5 grid (ELSCH064NM2), 8 mm IED"),
    GridDefinition("GR10MM0808", 64, _MAP_GR10MM0808, 10, "8x8 grid, 10 mm IED"),
    GridDefinition("GR04MM3208A", 64, _MAP_GR04MM3208, 4, "16x4 grid A, 4 mm IED"),
    GridDefinition("GR04MM3208B", 64, _MAP_GR04MM3208, 4, "16x4 grid B, 4 mm IED"),
    GridDefinition("GR04MM3208C", 64, _MAP_GR04MM3208, 4, "16x4 grid C, 4 mm IED"),
    GridDefinition("GR04MM3208D", 64, _MAP_GR04MM3208, 4, "16x4 grid D, 4 mm IED"),
    GridDefinition("GR04MM2610A", 64, _MAP_GR04MM2610A, 4, "13x5 grid A (2610), 4 mm IED"),
    GridDefinition("GR04MM2610B", 64, _MAP_GR04MM2610B, 4, "13x5 grid B (2610), 4 mm IED"),
    GridDefinition("GR04MM2610C", 64, _MAP_GR04MM2610C, 4, "13x5 grid C (2610), 4 mm IED"),
    GridDefinition("GR04MM2610D", 64, _MAP_GR04MM2610D, 4, "13x5 grid D (2610), 4 mm IED"),
    # Grid names used in previous recordings of the lab. Their channel map is
    # not defined yet -> map left as None (only the name is saved).
    GridDefinition("HD04MM2610A", 64, None, 4, "HD 13x5 grid A (map not defined here)"),
    GridDefinition("HD04MM2610B", 64, None, 4, "HD 13x5 grid B (map not defined here)"),
    GridDefinition("HD04MM2610C", 64, None, 4, "HD 13x5 grid C (map not defined here)"),
    GridDefinition("HD04MM2610D", 64, None, 4, "HD 13x5 grid D (map not defined here)"),
    GridDefinition("GR04MM2605A", 64, _MAP_GR04MM2605A, 4, "13x5 grid A (2605), 4 mm IED"),
    GridDefinition("GR04MM2605B", 64, _MAP_GR04MM2605B, 4, "13x5 grid B (2605), 4 mm IED"),
    # 96-channel grids
    GridDefinition("HD04MM1606", 96, _MAP_HD04MM1606, 4, "16x6 grid, 4 mm IED"),
    # 32-channel grids
    GridDefinition("HD10MM0804", 32, _MAP_8x4_COLUMNWISE, 10, "8x4 grid, 10 mm IED"),
    GridDefinition("HD08MM0804", 32, _MAP_8x4_COLUMNWISE, 8, "8x4 grid, 8 mm IED"),
    GridDefinition("CSIC08MM0804", 32, _MAP_CSIC08MM0804, 8, "CSIC 8x4 grid, 8 mm IED"),
    GridDefinition("Myomatrix32", 32, _column_map(32), 1, "Myomatrix 32 ch"),
    # 40-channel (intramuscular)
    GridDefinition("FhF40", 40, _column_map(40), 1, "Intramuscular FhF 40 ch"),
    GridDefinition("TF", 40, _column_map(40), 1, "Thin-film 40 ch"),
    # 16-channel / small arrays
    GridDefinition("CSIC08MM0802", 16, _MAP_CSIC08MM0802, 8, "CSIC 8x2 grid, 8 mm IED"),
    GridDefinition("FhF16", 16, _column_map(16), 1, "Intramuscular FhF 16 ch"),
    GridDefinition("TF16", 16, _column_map(16), 1, "Thin-film 16 ch"),
    GridDefinition("Myomatrix16", 16, _column_map(16), 1, "Myomatrix 16 ch"),
    GridDefinition("FhF12", 12, _column_map(12), 1, "Intramuscular FhF 12 ch"),
    GridDefinition("FhF24", 24, _column_map(24), 1, "Intramuscular FhF 24 ch"),
    GridDefinition("CSIC08MM0801", 8, _column_map(8), 1, "CSIC 8x1 array"),
    GridDefinition("Myomatrix8", 8, _column_map(8), 1, "Myomatrix 8 ch"),
    # Bipolar (Bio8-BP probe)
    GridDefinition("Bipolar8", 8, _column_map(8), 0, "8 independent bipolar channels (Bio8-BP)"),
    GridDefinition("iEMG_bip", 1, _column_map(1), 1, "Single intramuscular bipolar channel"),
    # Composite grids (more channels than one probe -> listed for completeness)
    GridDefinition("HD08MM0804_CSIC08MM0801_HD08MM0804", 72, _MAP_HD08_CSIC_HD08, 8, "Composite 72 ch"),
    GridDefinition("GR04MM2610ACD", 192, _column_map(192), 1, "Composite 192 ch"),
)

GRID_BY_NAME = {grid.name: grid for grid in GRID_CATALOGUE}

NO_GRID_SELECTED = "Not specified"


def grids_for_channel_count(n_channels: int) -> list[GridDefinition]:
    """Grids whose channel number fits in a probe with ``n_channels`` bio channels.

    Exact matches are returned first, then smaller grids (a probe can be used
    with a grid that uses fewer channels, e.g. 8 bipolar on a 16-ch probe).
    Called by: gui/setup_tab.SetupTab._fill_grid_combo
    """
    exact = [g for g in GRID_CATALOGUE if g.n_channels == n_channels]
    smaller = [g for g in GRID_CATALOGUE if g.n_channels < n_channels]
    return exact + sorted(smaller, key=lambda g: -g.n_channels)


def grid_map_as_text(grid_name: str) -> str:
    """Pretty-print the channel map of a grid (used for tooltips)."""
    grid = GRID_BY_NAME.get(grid_name)
    if grid is None or grid.channel_map is None:
        return "Channel map not available"
    rows = ["  ".join(f"{ch:3d}" for ch in row) for row in grid.channel_map]
    return f"{grid.name} channel map (rows x columns):\n" + "\n".join(rows)
