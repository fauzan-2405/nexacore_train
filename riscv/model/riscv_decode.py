from typing import NamedTuple


class DecodedInstruction(NamedTuple):
    opcode: int
    rd: int
    rs1: int
    rs2: int
    funct3: int
    funct7: int


def sign_extend(value: int, bits: int) -> int:
    """Sign-extends an unsigned integer of width `bits` to a signed Python int."""
    sign_bit = 1 << (bits - 1)
    mask = (1 << bits) - 1
    value &= mask
    return (value ^ sign_bit) - sign_bit


def decode(word: int) -> DecodedInstruction:
    """Extracts base fields from a 32-bit RISC-V instruction word."""
    word &= 0xFFFFFFFF

    opcode = word & 0x7F                 # bits [6:0]
    rd     = (word >> 7) & 0x1F          # bits [11:7]
    funct3 = (word >> 12) & 0x7          # bits [14:12]
    rs1    = (word >> 15) & 0x1F         # bits [19:15]
    rs2    = (word >> 20) & 0x1F         # bits [24:20]
    funct7 = (word >> 25) & 0x7F         # bits [31:25]

    return DecodedInstruction(opcode, rd, rs1, rs2, funct3, funct7)


def imm_i(word: int) -> int:
    """I-type immediate: imm[11:0] = inst[31:20]."""
    word &= 0xFFFFFFFF
    raw = (word >> 20) & 0xFFF
    return sign_extend(raw, 12)


def imm_s(word: int) -> int:
    """S-type immediate: imm[11:5] = inst[31:25], imm[4:0] = inst[11:7]."""
    word &= 0xFFFFFFFF
    imm_11_5 = (word >> 25) & 0x7F
    imm_4_0  = (word >> 7) & 0x1F
    raw = (imm_11_5 << 5) | imm_4_0
    return sign_extend(raw, 12)


def imm_b(word: int) -> int:
    """
    B-type immediate (13-bit signed, bit 0 is always 0):
    imm[12] = inst[31], imm[11] = inst[7],
    imm[10:5] = inst[30:25], imm[4:1] = inst[11:8], imm[0] = 0.
    """
    word &= 0xFFFFFFFF
    imm_12   = (word >> 31) & 0x1
    imm_11   = (word >> 7) & 0x1
    imm_10_5 = (word >> 25) & 0x3F
    imm_4_1  = (word >> 8) & 0xF
    raw = (imm_12 << 12) | (imm_11 << 11) | (imm_10_5 << 5) | (imm_4_1 << 1)
    return sign_extend(raw, 13)


def imm_u(word: int) -> int:
    """U-type immediate: imm[31:12] = inst[31:12], imm[11:0] = 0."""
    word &= 0xFFFFFFFF
    raw = word & 0xFFFFF000
    return sign_extend(raw, 32)


def imm_j(word: int) -> int:
    """
    J-type immediate (21-bit signed, bit 0 is always 0):
    imm[20] = inst[31], imm[19:12] = inst[19:12],
    imm[11] = inst[20], imm[10:1] = inst[30:21], imm[0] = 0.
    """
    word &= 0xFFFFFFFF
    imm_20    = (word >> 31) & 0x1
    imm_19_12 = (word >> 12) & 0xFF
    imm_11    = (word >> 20) & 0x1
    imm_10_1  = (word >> 21) & 0x3FF
    raw = (imm_20 << 20) | (imm_19_12 << 12) | (imm_11 << 11) | (imm_10_1 << 1)
    return sign_extend(raw, 21)


# if __name__ == "__main__":
#     # Required B-type assertions
#     assert imm_b(0xFE72C8E3) == -16, f"Expected -16, got {imm_b(0xFE72C8E3)}"
#     assert imm_b(0x0072C463) == 8, f"Expected 8, got {imm_b(0x0072C463)}"

#     # Sanity checks across the remaining formats
#     assert imm_i(0xFFF00093) == -1          # addi x1, x0, -1
#     assert imm_s(0xFE112E23) == -4          # sw x1, -4(x2)
#     assert imm_u(0x800000B7) == -0x80000000 # lui x1, 0x80000
#     assert imm_j(0xFFDFF0EF) == -4          # jal x1, -4

#     # Another checks
#     assert imm_i(0xFFC12303) == -4    # lw x6, -4(x2)
#     assert imm_i(0x00100293) == 1     # addi x5, x0, 1
#     assert imm_i(0x00A00513) == 10    # addi a0, x0, 10
#     assert imm_s(0x00512623) == 12    # sw x5, 12(x2)
#     assert imm_j(0xFF5FF06F) == -12   # jal x0, -12 (from test_vector_top.mem)

    #print("All immediate decoding assertions passed!")