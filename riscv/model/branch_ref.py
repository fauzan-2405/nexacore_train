"""Golden reference model for a RISC-V branch comparator."""


def _to_u32(val: int) -> int:
    """Mask an integer to an unsigned 32-bit value [0, 2**32 - 1]."""
    return val & 0xFFFFFFFF


def _to_s32(val: int) -> int:
    """Interpret a 32-bit value as a signed two's-complement integer."""
    u = _to_u32(val)
    return u - 0x100000000 if (u & 0x80000000) else u


def branch_ref(funct3: int, a: int, b: int) -> int:
    """
    Evaluate RISC-V branch condition for 32-bit operands `a` and `b`.

    funct3 encodings:
      0b000 (0): BEQ  - equal
      0b001 (1): BNE  - not equal
      0b010 (2): reserved -> 0
      0b011 (3): reserved -> 0
      0b100 (4): BLT  - signed less than (a < b)
      0b101 (5): BGE  - signed greater than or equal (a >= b)
      0b110 (6): BLTU - unsigned less than (a < b)
      0b111 (7): BGEU - unsigned greater than or equal (a >= b)

    Returns:
      1 if the branch condition holds, else 0.
    """
    fn = funct3 & 0x7
    ua, ub = _to_u32(a), _to_u32(b)
    sa, sb = _to_s32(a), _to_s32(b)

    if fn == 0b000:  # BEQ
        taken = ua == ub
    elif fn == 0b001:  # BNE
        taken = ua != ub
    elif fn == 0b100:  # BLT (signed)
        taken = sa < sb
    elif fn == 0b101:  # BGE (signed)
        taken = sa >= sb
    elif fn == 0b110:  # BLTU (unsigned)
        taken = ua < ub
    elif fn == 0b111:  # BGEU (unsigned)
        taken = ua >= ub
    else:  # 0b010, 0b011
        taken = False

    return 1 if taken else 0