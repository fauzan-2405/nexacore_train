def r_type(funct7: int, rs2: int, rs1: int, funct3: int, rd: int, opcode: int = 0x33) -> int:
    """Encodes a 32-bit R-type instruction word."""
    return (
        ((funct7 & 0x7F) << 25)
        | ((rs2 & 0x1F) << 20)
        | ((rs1 & 0x1F) << 15)
        | ((funct3 & 0x7) << 12)
        | ((rd & 0x1F) << 7)
        | (opcode & 0x7F)
    )


def i_type(imm: int, rs1: int, funct3: int, rd: int, opcode: int = 0x13) -> int:
    """Encodes a 32-bit I-type instruction word (inverse of imm_i)."""
    return (
        ((imm & 0xFFF) << 20)
        | ((rs1 & 0x1F) << 15)
        | ((funct3 & 0x7) << 12)
        | ((rd & 0x1F) << 7)
        | (opcode & 0x7F)
    )


def s_type(imm: int, rs2: int, rs1: int, funct3: int, opcode: int = 0x23) -> int:
    """Encodes a 32-bit S-type instruction word (inverse of imm_s)."""
    imm_11_5 = (imm >> 5) & 0x7F
    imm_4_0  = imm & 0x1F
    return (
        (imm_11_5 << 25)
        | ((rs2 & 0x1F) << 20)
        | ((rs1 & 0x1F) << 15)
        | ((funct3 & 0x7) << 12)
        | (imm_4_0 << 7)
        | (opcode & 0x7F)
    )


def b_type(imm: int, rs2: int, rs1: int, funct3: int, opcode: int = 0x63) -> int:
    """Encodes a 32-bit B-type instruction word (inverse of imm_b)."""
    if imm & 0x1:
        raise ValueError(f"B-type immediate must be 2-byte aligned, got {imm}")
    imm_12   = (imm >> 12) & 0x1
    imm_11   = (imm >> 11) & 0x1
    imm_10_5 = (imm >> 5) & 0x3F
    imm_4_1  = (imm >> 1) & 0xF
    return (
        (imm_12 << 31)
        | (imm_10_5 << 25)
        | ((rs2 & 0x1F) << 20)
        | ((rs1 & 0x1F) << 15)
        | ((funct3 & 0x7) << 12)
        | (imm_4_1 << 8)
        | (imm_11 << 7)
        | (opcode & 0x7F)
    )


def u_type(imm20: int, rd: int, opcode: int) -> int:
    """Encodes a 32-bit U-type instruction word from a 20-bit upper immediate."""
    return ((imm20 & 0xFFFFF) << 12) | ((rd & 0x1F) << 7) | (opcode & 0x7F)


def j_type(imm: int, rd: int, opcode: int = 0x6F) -> int:
    """Encodes a 32-bit J-type instruction word (inverse of imm_j)."""
    if imm & 0x1:
        raise ValueError(f"J-type immediate must be 2-byte aligned, got {imm}")
    imm_20    = (imm >> 20) & 0x1
    imm_19_12 = (imm >> 12) & 0xFF
    imm_11    = (imm >> 11) & 0x1
    imm_10_1  = (imm >> 1) & 0x3FF
    return (
        (imm_20 << 31)
        | (imm_10_1 << 21)
        | (imm_11 << 20)
        | (imm_19_12 << 12)
        | ((rd & 0x1F) << 7)
        | (opcode & 0x7F)
    )

def csr_insn(csr: int, rs1_or_uimm: int, funct3: int, rd: int, opcode: int = 0x73) -> int:
    """Encodes a 32-bit Zicsr instruction word with an unsigned 12-bit CSR address."""
    if not (0 <= csr <= 0xFFF):
        raise ValueError(f"CSR address out of 12-bit unsigned range [0, 0xFFF]: 0x{csr:X}")
    if not (0 <= rs1_or_uimm <= 0x1F):
        raise ValueError(f"rs1/uimm out of 5-bit unsigned range [0, 31]: {rs1_or_uimm}")
    if not (0 <= funct3 <= 0x7):
        raise ValueError(f"funct3 out of 3-bit range [0, 7]: {funct3}")
    if not (0 <= rd <= 0x1F):
        raise ValueError(f"rd out of 5-bit range [0, 31]: {rd}")
    return (
        ((csr & 0xFFF) << 20)
        | ((rs1_or_uimm & 0x1F) << 15)
        | ((funct3 & 0x7) << 12)
        | ((rd & 0x1F) << 7)
        | (opcode & 0x7F)
    )