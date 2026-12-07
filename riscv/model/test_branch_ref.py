import random
import pytest

from branch_ref import branch_ref
from riscv_encode import b_type
from iss import ISS

BR_BEQ  = 0x0  # 0b000
BR_BNE  = 0x1  # 0b001
BR_UN2  = 0x2  # 0b010 (unassigned)
BR_UN3  = 0x3  # 0b011 (unassigned)
BR_BLT  = 0x4  # 0b100
BR_BGE  = 0x5  # 0b101
BR_BLTU = 0x6  # 0b110
BR_BGEU = 0x7  # 0b111

# (name, funct3, a, b, expected)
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
def test_branch_ref_table(name, funct3, a, b, expected):
    res = branch_ref(funct3, a, b)
    assert int(res) == expected
    assert int(res) in (0, 1)


@pytest.mark.parametrize(
    "name, funct3",
    [
        ("BEQ",  BR_BEQ),
        ("BNE",  BR_BNE),
        ("BLT",  BR_BLT),
        ("BGE",  BR_BGE),
        ("BLTU", BR_BLTU),
        ("BGEU", BR_BGEU),
    ],
    ids=lambda x: x if isinstance(x, str) else None,
)
def test_iss_matches_branch_ref(name, funct3):
    """Cross-check ISS branch outcomes against branch_ref across random pairs."""
    rng = random.Random(2026)
    word = b_type(12, rs2=2, rs1=1, funct3=funct3)

    for _ in range(50):
        a = rng.getrandbits(32)
        b = rng.getrandbits(32)

        cpu = ISS([word])
        cpu.regs[1] = a
        cpu.regs[2] = b
        cpu.step()

        iss_taken = 1 if cpu.pc == 0x0C else 0
        ref_taken = int(branch_ref(funct3, a, b))
        assert iss_taken == ref_taken, (
            f"{name} mismatch for a=0x{a:08X}, b=0x{b:08X}: "
            f"ISS={iss_taken}, branch_ref={ref_taken}"
        )