import random
import pytest

from branch_ref import (
    BR_BEQ,
    BR_BNE,
    BR_BLT,
    BR_BGE,
    BR_BLTU,
    BR_BGEU,
    branch_ref,
)
from riscv_encode import b_type
from iss import ISS

MASK32 = 0xFFFFFFFF

BR_UN2 = 0x2  # 0b010 (unassigned)
BR_UN3 = 0x3  # 0b011 (unassigned)

# (name, funct3, a, b, expected_when_enabled)
BRANCH_REF_CASES = [
    # --- Column 1: Equal negative boundary (0x80000000, 0x80000000) ---
    ("BEQ  (0x80000000, 0x80000000)", BR_BEQ,  0x80000000, 0x80000000, 1),
    ("BNE  (0x80000000, 0x80000000)", BR_BNE,  0x80000000, 0x80000000, 0),
    ("UN2  (0x80000000, 0x80000000)", BR_UN2,  0x80000000, 0x80000000, 0),
    ("UN3  (0x80000000, 0x80000000)", BR_UN3,  0x80000000, 0x80000000, 0),
    ("BLT  (0x80000000, 0x80000000)", BR_BLT,  0x80000000, 0x80000000, 0),
    ("BGE  (0x80000000, 0x80000000)", BR_BGE,  0x80000000, 0x80000000, 1),
    ("BLTU (0x80000000, 0x80000000)", BR_BLTU, 0x80000000, 0x80000000, 0),
    ("BGEU (0x80000000, 0x80000000)", BR_BGEU, 0x80000000, 0x80000000, 1),

    # --- Column 2: Signed/unsigned disagreement (0xFFFFFFFF, 1) ---
    ("BEQ  (0xFFFFFFFF, 0x00000001)", BR_BEQ,  0xFFFFFFFF, 0x00000001, 0),
    ("BNE  (0xFFFFFFFF, 0x00000001)", BR_BNE,  0xFFFFFFFF, 0x00000001, 1),
    ("UN2  (0xFFFFFFFF, 0x00000001)", BR_UN2,  0xFFFFFFFF, 0x00000001, 0),
    ("UN3  (0xFFFFFFFF, 0x00000001)", BR_UN3,  0xFFFFFFFF, 0x00000001, 0),
    ("BLT  (0xFFFFFFFF, 0x00000001)", BR_BLT,  0xFFFFFFFF, 0x00000001, 1),
    ("BGE  (0xFFFFFFFF, 0x00000001)", BR_BGE,  0xFFFFFFFF, 0x00000001, 0),
    ("BLTU (0xFFFFFFFF, 0x00000001)", BR_BLTU, 0xFFFFFFFF, 0x00000001, 0),
    ("BGEU (0xFFFFFFFF, 0x00000001)", BR_BGEU, 0xFFFFFFFF, 0x00000001, 1),

    # --- Column 3: Reversed signed/unsigned disagreement (1, 0xFFFFFFFF) ---
    ("BEQ  (0x00000001, 0xFFFFFFFF)", BR_BEQ,  0x00000001, 0xFFFFFFFF, 0),
    ("BNE  (0x00000001, 0xFFFFFFFF)", BR_BNE,  0x00000001, 0xFFFFFFFF, 1),
    ("UN2  (0x00000001, 0xFFFFFFFF)", BR_UN2,  0x00000001, 0xFFFFFFFF, 0),
    ("UN3  (0x00000001, 0xFFFFFFFF)", BR_UN3,  0x00000001, 0xFFFFFFFF, 0),
    ("BLT  (0x00000001, 0xFFFFFFFF)", BR_BLT,  0x00000001, 0xFFFFFFFF, 0),
    ("BGE  (0x00000001, 0xFFFFFFFF)", BR_BGE,  0x00000001, 0xFFFFFFFF, 1),
    ("BLTU (0x00000001, 0xFFFFFFFF)", BR_BLTU, 0x00000001, 0xFFFFFFFF, 1),
    ("BGEU (0x00000001, 0xFFFFFFFF)", BR_BGEU, 0x00000001, 0xFFFFFFFF, 0),

    # --- Column 4: INT32_MIN vs INT32_MAX (0x80000000, 0x7FFFFFFF) ---
    ("BEQ  (0x80000000, 0x7FFFFFFF)", BR_BEQ,  0x80000000, 0x7FFFFFFF, 0),
    ("BNE  (0x80000000, 0x7FFFFFFF)", BR_BNE,  0x80000000, 0x7FFFFFFF, 1),
    ("UN2  (0x80000000, 0x7FFFFFFF)", BR_UN2,  0x80000000, 0x7FFFFFFF, 0),
    ("UN3  (0x80000000, 0x7FFFFFFF)", BR_UN3,  0x80000000, 0x7FFFFFFF, 0),
    ("BLT  (0x80000000, 0x7FFFFFFF)", BR_BLT,  0x80000000, 0x7FFFFFFF, 1),
    ("BGE  (0x80000000, 0x7FFFFFFF)", BR_BGE,  0x80000000, 0x7FFFFFFF, 0),
    ("BLTU (0x80000000, 0x7FFFFFFF)", BR_BLTU, 0x80000000, 0x7FFFFFFF, 0),
    ("BGEU (0x80000000, 0x7FFFFFFF)", BR_BGEU, 0x80000000, 0x7FFFFFFF, 1),
]


@pytest.mark.parametrize(
    "name, funct3, a, b, expected",
    BRANCH_REF_CASES,
    ids=[case[0] for case in BRANCH_REF_CASES],
)
def test_branch_ref_table_enabled(name, funct3, a, b, expected):
    assert branch_ref(funct3, a, b, branch_en=1) == expected
    assert branch_ref(funct3, a, b) == expected  # default branch_en=1


def test_branch_en_disabled_forces_zero():
    """Whenever branch_en=0, taken must be 0 even on conditions that would otherwise be 1."""
    for _name, funct3, a, b, _exp in BRANCH_REF_CASES:
        assert branch_ref(funct3, a, b, branch_en=0) == 0

    rng = random.Random(2026)
    for _ in range(32):
        a = rng.getrandbits(32)
        b = rng.getrandbits(32)
        for fn in range(8):
            assert branch_ref(fn, a, a, branch_en=0) == 0
            assert branch_ref(fn, a, b, branch_en=0) == 0


VALID_BRANCH_OPS = [
    ("BEQ",  BR_BEQ),
    ("BNE",  BR_BNE),
    ("BLT",  BR_BLT),
    ("BGE",  BR_BGE),
    ("BLTU", BR_BLTU),
    ("BGEU", BR_BGEU),
]


@pytest.mark.parametrize(
    "name, funct3",
    VALID_BRANCH_OPS,
    ids=[op[0] for op in VALID_BRANCH_OPS],
)
def test_iss_matches_branch_ref(name, funct3):
    """Cross-check ISS branch decision against branch_ref(branch_en=1) across corner, near-equal, and random pairs."""
    rng = random.Random(2026)
    word = b_type(12, rs2=2, rs1=1, funct3=funct3)  # PC=0 -> taken: 0x0C, not taken: 0x04

    pairs: list[tuple[int, int]] = [
        (0x00000000, 0x00000000),
        (0xFFFFFFFF, 0x00000001),
        (0x00000001, 0xFFFFFFFF),
        (0x80000000, 0x7FFFFFFF),
        (0x7FFFFFFF, 0x80000000),
    ]

    for _ in range(20):
        a = rng.getrandbits(32)
        pairs.append((a, a))
        pairs.append((a, (a + 1) & MASK32))
        pairs.append((a, (a - 1) & MASK32))

    for _ in range(50):
        pairs.append((rng.getrandbits(32), rng.getrandbits(32)))

    for a, b in pairs:
        cpu = ISS([word])
        cpu.regs[1] = a
        cpu.regs[2] = b
        cpu.step()

        iss_taken = 1 if cpu.pc == 0x0C else 0
        ref_taken = branch_ref(funct3, a, b, branch_en=1)
        assert iss_taken == ref_taken, (
            f"{name} mismatch for a=0x{a:08X}, b=0x{b:08X}: "
            f"ISS={iss_taken}, branch_ref={ref_taken}"
        )