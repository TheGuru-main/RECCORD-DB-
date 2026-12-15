"""
RECCORD DB — Guru Separation Protocol (platform grid).

Grid: 64 rows x PLATFORM_COLS columns. The width comes from the language
boards in app/core/boards.py, not from a hardcoded number.

Rules:
  - User signup: Startrow from full name + phone uID (platform grid, full columns).
  - Org signup: Startrow from org name + org phone.
  - Worker: no Startrow at register.
  - Object / vote: k = 0..4 replicas, D = 8.
  - Placement version 3 (current): D = 3, col_k = (c + k) mod GRID_COLS, c = global index.
  - Placement version 2: D = 8, read-only for records placed before version 3.
  - Placement version 1 (legacy, 54 columns): kept only to read old records.
  - Never SQL UUID for placement math.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Literal

from app.core.boards import (
    PLATFORM_COLS,
    board_for_language,
    first_letter_index,
    letter_chain,
)
from app.core.identity import require_phone_uid

AccountType = Literal["regular", "organisation"]

GRID_ROWS = 64
FACE_COLS = 1331                   # the grid face width (Accodite face); boards occupy the first columns
GRID_COLS = FACE_COLS
PLACEMENT_VERSION = 3

LEGACY_GRID_COLS = 54              # version 1 only, to read old records

RACK_JUMP = 3                      # D (version 3)
LEGACY_V2_RACK_JUMP = 8            # D used by placement version 2
NUM_SPLITS = 5                     # k = 0..4


@dataclass(frozen=True)
class GSPPlacement:
    kind: str  # "user_signup" | "org_signup" | "object" | "vote"
    account_type: AccountType
    account_uid: str
    label: str
    L: int
    S: int
    c: int
    alphabet_len: int
    language: str
    start_row: int
    start_col: int
    key: str
    splits: tuple[tuple[int, int, int], ...]
    cell_index: int
    placement_version: int = PLACEMENT_VERSION


def normalize_label(name: str) -> str:
    composed = unicodedata.normalize("NFC", name or "")
    normalized = "".join(composed.split())
    if not normalized:
        raise ValueError("name must not be empty")
    return normalized


def sum_uid(phone_uid: str) -> int:
    phone = require_phone_uid(phone_uid, field="phone_uid")
    return sum(int(ch) for ch in phone if ch.isdigit())


def alphabet_for_language(language: str | None) -> str:
    return board_for_language(language)[1]


def compute_start_row(L: int, S: int) -> int:
    """start_row = ((L + S - 1) mod 64) + 1"""
    return ((L + S - 1) % GRID_ROWS) + 1


def split_cell(*, start_row_1: int, c: int, k: int, D: int = RACK_JUMP) -> tuple[int, int]:
    """Version 3: col_k = (c + k) mod GRID_COLS, row_k = ((start_row - 1 + k*D) mod 64) + 1, D = 3"""
    col_k = (c + k) % GRID_COLS
    row_k = ((start_row_1 - 1 + k * D) % GRID_ROWS) + 1
    return row_k, col_k


def cell_index_0(row_1: int, col_0: int) -> int:
    return (row_1 - 1) * GRID_COLS + col_0


def split_cell_v1(*, start_row_1: int, c: int, k: int, alphabet_len: int, D: int = LEGACY_V2_RACK_JUMP) -> tuple[int, int]:
    """Legacy version 1 (54 columns), used only to read records placed before version 2."""
    mod = max(1, alphabet_len)
    col_k = ((c + k) % mod) % LEGACY_GRID_COLS
    row_k = ((start_row_1 - 1 + k * D) % GRID_ROWS) + 1
    return row_k, col_k


def cell_index_v1(row_1: int, col_0: int) -> int:
    return (row_1 - 1) * LEGACY_GRID_COLS + col_0


def _place(
    *,
    kind: str,
    account_type: AccountType,
    account_uid: str,
    label: str,
    language: str | None,
    with_replicas: bool,
) -> GSPPlacement:
    phone = require_phone_uid(account_uid, field="account_uid")
    label_norm = normalize_label(label)

    L = len(label_norm)
    code, alpha = board_for_language(language)
    if with_replicas:
        chain = letter_chain(label_norm, language)
        c = chain[0]
        S = sum(chain)
    else:
        S = sum_uid(phone)
        c = first_letter_index(label_norm, language)
    srow = compute_start_row(L, S)

    k_range = range(NUM_SPLITS) if with_replicas else range(1)

    splits: list[tuple[int, int, int]] = []
    for k in k_range:
        row_k, col_k = split_cell(start_row_1=srow, c=c, k=k)
        splits.append((k, row_k, col_k))

    primary_row, primary_col = splits[0][1], splits[0][2]
    key = f"{label_norm}:{phone}"

    return GSPPlacement(
        kind=kind,
        account_type=account_type,
        account_uid=phone,
        label=label_norm,
        L=L,
        S=S,
        c=c,
        alphabet_len=len(alpha),
        language=(language or "en"),
        start_row=srow,
        start_col=primary_col,
        key=key,
        splits=tuple(splits),
        cell_index=cell_index_0(primary_row, primary_col),
        placement_version=PLACEMENT_VERSION,
    )


def place_user_signup(*, phone_uid: str, full_name: str, language: str | None = "en") -> GSPPlacement:
    """Regular user at signup: Startrow only, recognized by name + uID."""
    return _place(
        kind="user_signup",
        account_type="regular",
        account_uid=phone_uid,
        label=full_name,
        language=language,
        with_replicas=False,
    )


def place_org_signup(*, phone_uid: str, org_display_name: str, language: str | None = "en") -> GSPPlacement:
    """Organisation at signup: fixed org Startrow (name + org phone). No worker Startrow."""
    return _place(
        kind="org_signup",
        account_type="organisation",
        account_uid=phone_uid,
        label=org_display_name,
        language=language,
        with_replicas=False,
    )


def place_object(
    *,
    account_type: AccountType,
    account_phone_uid: str,
    object_name: str,
    language: str | None = "en",
) -> GSPPlacement:
    """Object commit with replicas (k=0..4, D=8).
    regular -> user phone; organisation/worker -> organisation phone.
    """
    return _place(
        kind="object",
        account_type=account_type,
        account_uid=account_phone_uid,
        label=object_name,
        language=language,
        with_replicas=True,
    )


def place_vote(*, voter_name: str, voter_phone: str, language: str | None = "en") -> GSPPlacement:
    """Vote placement: voter name + phone, with replicas."""
    return _place(
        kind="vote",
        account_type="regular",
        account_uid=voter_phone,
        label=voter_name,
        language=language,
        with_replicas=True,
    )


def split_cell_v2(*, start_row_1: int, c: int, k: int) -> tuple[int, int]:
    """Placement version 2 (D = 8), used to read records placed before version 3."""
    col_k = (c + k) % GRID_COLS
    row_k = ((start_row_1 - 1 + k * LEGACY_V2_RACK_JUMP) % GRID_ROWS) + 1
    return row_k, col_k
