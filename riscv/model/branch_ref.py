"""Reference model for the 32-bit RV32I branch comparator."""

from riscv_decode import sign_extend

MASK32 = 0xFFFFFFFF

BR_BEQ  = 0x0  # 0b000
BR_BNE  = 0x1  # 0b001
BR_BLT  = 0x4  # 0b100
BR_BGE  = 0x5  # 0b101
BR_BLTU = 0x6  # 0b110
BR_BGEU = 0x7  # 0b111


def branch_ref(funct3: int, a: int, b: int, branch_en: int = 1) -> int:
    """Evaluate RV32I branch condition.

    Returns 1 if `branch_en` is 1 and the condition specified by `funct3` holds,
    otherwise returns 0 (including for unassigned `funct3` codes 2 and 3).
    """
    if not (branch_en & 0x1):
        return 0

    fn = funct3 & 0x7
    a_u = a & MASK32
    b_u = b & MASK32
    a_s = sign_extend(a_u, 32)
    b_s = sign_extend(b_u, 32)

    if fn == BR_BEQ:
        taken = a_u == b_u
    elif fn == BR_BNE:
        taken = a_u != b_u
    elif fn == BR_BLT:
        taken = a_s < b_s
    elif fn == BR_BGE:
        taken = a_s >= b_s
    elif fn == BR_BLTU:
        taken = a_u < b_u
    elif fn == BR_BGEU:
        taken = a_u >= b_u
    else:
        taken = False

    return 1 if taken else 0