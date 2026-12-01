import pytest
from riscv_decode import decode, imm_i, imm_s, imm_b, imm_u, imm_j

def fmt_param(val):
    if isinstance(val, int) and val > 0xFFFF:
        return f"0x{val:08X}"
    return None  # Let pytest use its default formatting for expected values

# (word, (opcode, rd, rs1, rs2, funct3, funct7))
DECODE_CASES = [
    (0x407302B3, (0x33,  5, 6,  7, 0x0, 0x20)),  # sub x5, x6, x7
    (0x007302B3, (0x33,  5, 6,  7, 0x0, 0x00)),  # add x5, x6, x7
    (0x00A00513, (0x13, 10, 0, 10, 0x0, 0x00)),  # addi a0, x0, 10
    (0xFFC12303, (0x03,  6, 2, 28, 0x2, 0x7F)),  # lw x6, -4(x2)
    (0x00512623, (0x23, 12, 2,  5, 0x2, 0x00)),  # sw x5, 12(x2)
    (0xFE72C8E3, (0x63, 17, 5,  7, 0x4, 0x7F)),  # blt x5, x7, -16
]

IMM_I_CASES = [
    (0x00100293,     1),  # addi x5, x0, 1
    (0x00A00513,    10),  # addi a0, x0, 10
    (0xFFC12303,    -4),  # lw x6, -4(x2)
    (0xFFF00093,    -1),  # addi x1, x0, -1
    (0x7FF00093,  2047),  # addi x1, x0, 2047 (max positive 12-bit)
    (0x80000093, -2048),  # addi x1, x0, -2048 (min negative 12-bit)
]

IMM_S_CASES = [
    (0x00512623,    12),  # sw x5, 12(x2)
    (0xFE112E23,    -4),  # sw x1, -4(x2)
    (0x00112023,     0),  # sw x1, 0(x2)
    (0x7E112FA3,  2047),  # sw x1, 2047(x2) (max positive 12-bit)
    (0x80112023, -2048),  # sw x1, -2048(x2) (min negative 12-bit)
]

IMM_B_CASES = [
    (0x0072C463,     8),  # blt x5, x7, +8
    (0xFE72C8E3,   -16),  # blt x5, x7, -16
    (0x7E72CFE3,  4094),  # blt x5, x7, +4094 (max positive 13-bit)
    (0x8072C063, -4096),  # blt x5, x7, -4096 (min negative 13-bit)
]

IMM_U_CASES = [
    (0x000010B7,      0x1000),  # lui x1, 0x1 (4096)
    (0x123452B7,  0x12345000),  # lui x5, 0x12345
    (0x7FFFF0B7,  0x7FFFF000),  # lui x1, 0x7FFFF (max positive)
    (0x800000B7, -0x80000000),  # lui x1, 0x80000 (min negative)
    (0xFFFFF0B7,     -0x1000),  # lui x1, 0xFFFFF (-4096)
]

IMM_J_CASES = [
    (0x008000EF,        8),  # jal x1, +8
    (0xFFDFF0EF,       -4),  # jal x1, -4
    (0xFF5FF06F,      -12),  # jal x0, -12 (from test_vector_top.mem)
    (0x7FFFF0EF,  1048574),  # jal x1, +1048574 (max positive 21-bit)
    (0x800000EF, -1048576),  # jal x1, -1048576 (min negative 21-bit)
]


@pytest.mark.parametrize("word, expected", DECODE_CASES, ids=fmt_param)
def test_decode(word, expected):
    # NamedTuple compares equal directly against a standard tuple
    assert decode(word) == expected


@pytest.mark.parametrize("word, expected", IMM_I_CASES, ids=fmt_param)
def test_imm_i(word, expected):
    assert imm_i(word) == expected


@pytest.mark.parametrize("word, expected", IMM_S_CASES, ids=fmt_param)
def test_imm_s(word, expected):
    assert imm_s(word) == expected


@pytest.mark.parametrize("word, expected", IMM_B_CASES, ids=fmt_param)
def test_imm_b(word, expected):
    assert imm_b(word) == expected


@pytest.mark.parametrize("word, expected", IMM_U_CASES, ids=fmt_param)
def test_imm_u(word, expected):
    assert imm_u(word) == expected


@pytest.mark.parametrize("word, expected", IMM_J_CASES, ids=fmt_param)
def test_imm_j(word, expected):
    assert imm_j(word) == expected