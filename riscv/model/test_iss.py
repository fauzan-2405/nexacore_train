import random
import pytest
from riscv_decode import imm_b, imm_j
from riscv_encode import r_type, i_type, b_type, u_type, j_type
from alu_ref import alu_ref
from iss import ISS


# ------------------------------------------------------------------
# 1. Encoder Sanity Checks & Exhaustive/Boundary Round-Trips
# ------------------------------------------------------------------
def test_encoding_helpers():
    assert r_type(0, 5, 6, 0, 6) == 0x00530333       # add x6, x6, x5
    assert i_type(-1, 0, 0, 5) == 0xFFF00293         # addi x5, x0, -1
    assert b_type(-16, 7, 5, 4) == 0xFE72C8E3        # blt x5, x7, -16
    assert b_type(8, 7, 5, 4) == 0x0072C463          # blt x5, x7, +8
    assert j_type(-12, 0) == 0xFF5FF06F              # jal x0, -12
    assert u_type(0x80000, 1, 0x37) == 0x800000B7    # lui x1, 0x80000


def test_b_type_round_trip():
    # Every valid even offset in 13-bit signed range [-4096, 4094]
    for off in range(-4096, 4096, 2):
        word = b_type(off, rs2=7, rs1=5, funct3=4)
        assert imm_b(word) == off


def test_j_type_round_trip():
    # Sampled sweep across [-1048576, 1048574] + dense low range + exact boundaries
    offsets = set(range(-8192, 8192, 2))
    offsets.update(range(-1048576, 1048576, 510))  # 510 is even & exercises all bit fields
    offsets.update([
        -1048576, -1048574,  # min negative 21-bit boundaries
        -4096, -2048, -2, 0, 2, 2048, 4096,  # bit-11 / bit-12 / bit-20 transitions
        1048572, 1048574,    # max positive 21-bit boundaries
    ])
    for off in offsets:
        word = j_type(off, rd=1)
        assert imm_j(word) == off


# ------------------------------------------------------------------
# 2. R-type & I-type ALU Table
# ------------------------------------------------------------------
# (name, instruction word, x1 value, x2 value, expected x3)
ALU_CASES = [
    ("add 0x80000000 + 1",           r_type(0x00, 2, 1, 0x0, 3),   0x80000000, 0x00000001, 0x80000001),
    ("add wrap 0xFFFFFFFF + 0x1F",   r_type(0x00, 2, 1, 0x0, 3),   0xFFFFFFFF, 0x0000001F, 0x0000001E),
    ("add wrap 0xFFFFFFFF + 1",      r_type(0x00, 2, 1, 0x0, 3),   0xFFFFFFFF, 0x00000001, 0x00000000),
    ("add signed overflow",          r_type(0x00, 2, 1, 0x0, 3),   0x7FFFFFFF, 0x00000001, 0x80000000),

    ("sub underflow",                r_type(0x20, 2, 1, 0x0, 3),   0x80000000, 0x00000001, 0x7FFFFFFF),
    ("sub wrap",                     r_type(0x20, 2, 1, 0x0, 3),   0xFFFFFFFF, 0x0000001F, 0xFFFFFFE0),

    ("sll shift out msb",            r_type(0x00, 2, 1, 0x1, 3),   0x80000000, 0x00000001, 0x00000000),
    ("sll 0xFFFFFFFF by 31",         r_type(0x00, 2, 1, 0x1, 3),   0xFFFFFFFF, 0x0000001F, 0x80000000),
    ("sll ignores upper rs2 bits",   r_type(0x00, 2, 1, 0x1, 3),   0x00000001, 0xFFFFFF20, 0x00000001),

    ("slt 0x80000000 < 1",           r_type(0x00, 2, 1, 0x2, 3),   0x80000000, 0x00000001, 0x00000001),
    ("slt 0xFFFFFFFF < 0x1F",        r_type(0x00, 2, 1, 0x2, 3),   0xFFFFFFFF, 0x0000001F, 0x00000001),
    ("slt signed false",             r_type(0x00, 2, 1, 0x2, 3),   0x00000001, 0xFFFFFFFF, 0x00000000),

    ("sltu 0x80000000 < 1",          r_type(0x00, 2, 1, 0x3, 3),   0x80000000, 0x00000001, 0x00000000),
    ("sltu 0xFFFFFFFF < 0x1F",       r_type(0x00, 2, 1, 0x3, 3),   0xFFFFFFFF, 0x0000001F, 0x00000000),
    ("sltu unsigned true",           r_type(0x00, 2, 1, 0x3, 3),   0x00000001, 0x80000000, 0x00000001),

    ("xor 0x80000000 ^ 1",           r_type(0x00, 2, 1, 0x4, 3),   0x80000000, 0x00000001, 0x80000001),
    ("xor 0xFFFFFFFF ^ 0x1F",        r_type(0x00, 2, 1, 0x4, 3),   0xFFFFFFFF, 0x0000001F, 0xFFFFFFE0),

    ("srl 0x80000000 by 1",          r_type(0x00, 2, 1, 0x5, 3),   0x80000000, 0x00000001, 0x40000000),
    ("srl 0xFFFFFFFF by 31",         r_type(0x00, 2, 1, 0x5, 3),   0xFFFFFFFF, 0x0000001F, 0x00000001),

    ("sra 0x80000000 by 1",          r_type(0x20, 2, 1, 0x5, 3),   0x80000000, 0x00000001, 0xC0000000),
    ("sra 0xFFFFFFFF by 31",         r_type(0x20, 2, 1, 0x5, 3),   0xFFFFFFFF, 0x0000001F, 0xFFFFFFFF),

    ("or 0x80000000 | 1",            r_type(0x00, 2, 1, 0x6, 3),   0x80000000, 0x00000001, 0x80000001),
    ("or 0xFFFFFFFF | 0x1F",         r_type(0x00, 2, 1, 0x6, 3),   0xFFFFFFFF, 0x0000001F, 0xFFFFFFFF),

    ("and 0x80000000 & 1",           r_type(0x00, 2, 1, 0x7, 3),   0x80000000, 0x00000001, 0x00000000),
    ("and 0xFFFFFFFF & 0x1F",        r_type(0x00, 2, 1, 0x7, 3),   0xFFFFFFFF, 0x0000001F, 0x0000001F),

    # --- I-type ALU (opcode 0x13) ---
    ("addi bit30 set (1024)",        i_type(1024, 0, 0x0, 3),       0x00000000, 0x00000000, 0x00000400),
    ("addi wrap 0xFFFFFFFF + 1",     i_type(1,    1, 0x0, 3),       0xFFFFFFFF, 0x00000000, 0x00000000),
    ("addi wrap 0x7FFFFFFF + 1",     i_type(1,    1, 0x0, 3),       0x7FFFFFFF, 0x00000000, 0x80000000),
    ("slti negative < 0",            i_type(0,    1, 0x2, 3),       0xFFFFFFFF, 0x00000000, 0x00000001),
    ("sltiu imm=-1 with 0",          i_type(-1,   1, 0x3, 3),       0x00000000, 0x00000000, 0x00000001),
    ("sltiu imm=-1 with 0xFFFFFFFE", i_type(-1,   1, 0x3, 3),       0xFFFFFFFE, 0x00000000, 0x00000001),
    ("sltiu imm=-1 with 0xFFFFFFFF", i_type(-1,   1, 0x3, 3),       0xFFFFFFFF, 0x00000000, 0x00000000),
    ("xori not idiom (imm=-1)",      i_type(-1,   1, 0x4, 3),       0x12345678, 0x00000000, 0xEDCBA987),
    ("ori sign-extended imm",        i_type(-16,  1, 0x6, 3),       0x00000005, 0x00000000, 0xFFFFFFF5),
    ("andi sign-extended imm",       i_type(-16,  1, 0x7, 3),       0x1234567F, 0x00000000, 0x12345670),
    ("slli by 31",                   i_type(31,   1, 0x1, 3),       0x00000001, 0x00000000, 0x80000000),
    ("slli by 0",                    i_type(0,    1, 0x1, 3),       0x80000000, 0x00000000, 0x80000000),
    ("srli 0x80000000 by 31",        i_type(31,   1, 0x5, 3),       0x80000000, 0x00000000, 0x00000001),
    ("srli by 0",                    i_type(0,    1, 0x5, 3),       0x80000000, 0x00000000, 0x80000000),
    ("srai 0x80000000 by 31",        i_type(0x400 | 31, 1, 0x5, 3), 0x80000000, 0x00000000, 0xFFFFFFFF),
    ("srai by 0",                    i_type(0x400 | 0,  1, 0x5, 3), 0x80000000, 0x00000000, 0x80000000),
]


@pytest.mark.parametrize(
    "name, word, a, b, expected",
    ALU_CASES,
    ids=[case[0] for case in ALU_CASES],
)
def test_alu_operations(name, word, a, b, expected):
    cpu = ISS([word])
    cpu.regs[1] = a
    cpu.regs[2] = b
    cpu.step()

    assert cpu.regs[3] == expected
    assert cpu.regs[1] == a
    if (word & 0x7F) == 0x33:  # R-type uses rs2=x2
        assert cpu.regs[2] == b


def test_addi_bit30_writes_x1():
    word = i_type(1024, 0, 0x0, 1)
    cpu = ISS([word])
    cpu.step()
    assert cpu.regs[1] == 1024


# ------------------------------------------------------------------
# 3. LUI, AUIPC, JAL, JALR & All 6 Branches
# ------------------------------------------------------------------
@pytest.mark.parametrize(
    "imm20, expected",
    [
        (0x12345, 0x12345000),
        (0x80000, 0x80000000),  # negative imm_u case masked to unsigned 32-bit
    ],
)
def test_lui(imm20, expected):
    word = u_type(imm20, rd=1, opcode=0x37)
    cpu = ISS([word])
    ret = cpu.step()
    assert cpu.regs[1] == expected
    assert ret == (0x00, word, 1, expected, 0x04)


def test_auipc_nonzero_pc_negative_imm():
    # Place AUIPC at PC = 0x2000 (word index 0x800) with negative imm20 = 0xFFFFF (-0x1000)
    word = u_type(0xFFFFF, rd=2, opcode=0x17)
    imem = [0] * 0x801
    imem[0x800] = word
    cpu = ISS(imem)
    cpu.pc = 0x2000

    ret = cpu.step()
    assert cpu.regs[2] == 0x1000  # 0x2000 + (-0x1000) = 0x1000
    assert cpu.pc == 0x2004
    assert ret == (0x2000, word, 2, 0x1000, 0x2004)


def test_jal_forward_backward_and_x0():
    # Forward JAL from PC=0x00 (+12 -> 0x0C) writing link (0x04) to x1
    fwd_word = j_type(12, rd=1)
    cpu = ISS([fwd_word, 0, 0, 0])
    ret_fwd = cpu.step()
    assert cpu.regs[1] == 0x04
    assert cpu.pc == 0x0C
    assert ret_fwd == (0x00, fwd_word, 1, 0x04, 0x0C)

    # Backward JAL from PC=0x10 (-8 -> 0x08) writing link (0x14) to x1
    bwd_word = j_type(-8, rd=1)
    imem = [0] * 8
    imem[4] = bwd_word  # index 4 -> PC = 0x10
    cpu_bwd = ISS(imem, start_pc=0x10)
    ret_bwd = cpu_bwd.step()
    assert cpu_bwd.regs[1] == 0x14
    assert cpu_bwd.pc == 0x08
    assert ret_bwd == (0x10, bwd_word, 1, 0x14, 0x08)

    # JAL with rd = x0: must keep x0 == 0 and retire (rd=0, rd_value=0)
    x0_word = j_type(8, rd=0)
    cpu_x0 = ISS([x0_word, 0, 0])
    ret_x0 = cpu_x0.step()
    assert cpu_x0.regs[0] == 0
    assert ret_x0 == (0x00, x0_word, 0, 0, 0x08)


def test_jalr():
    # Case 1: `jalr x1, x1, 0` at PC=0x08 when x1=0x20 -> must jump to old x1 (0x20)
    # and write link address (0x0C) into x1
    word_same = i_type(0, rs1=1, funct3=0x0, rd=1, opcode=0x67)
    imem = [0] * 16
    imem[2] = word_same  # PC = 0x08
    cpu = ISS(imem, start_pc=0x08)
    cpu.regs[1] = 0x20

    ret = cpu.step()
    assert cpu.pc == 0x20
    assert cpu.regs[1] == 0x0C
    assert ret == (0x08, word_same, 1, 0x0C, 0x20)

    # Case 2: Odd target -> x1 = 0x11, imm = 0 gives next_pc = 0x10 (LSB cleared)
    word_odd = i_type(0, rs1=1, funct3=0x0, rd=2, opcode=0x67)
    cpu_odd = ISS([word_odd])
    cpu_odd.regs[1] = 0x11

    ret_odd = cpu_odd.step()
    assert cpu_odd.pc == 0x10
    assert cpu_odd.regs[2] == 0x04
    assert ret_odd == (0x00, word_odd, 2, 0x04, 0x10)

    # Case 3: Non-zero immediate -> `jalr x1, x2, 8` when x2 = 0x10 -> next_pc = 0x18
    word_offset = i_type(8, rs1=2, funct3=0x0, rd=1, opcode=0x67)
    cpu_off = ISS([word_offset] + [0] * 7)
    cpu_off.regs[2] = 0x10

    ret_off = cpu_off.step()
    assert cpu_off.pc == 0x18
    assert cpu_off.regs[1] == 0x04
    assert cpu_off.regs[2] == 0x10
    assert ret_off == (0x00, word_offset, 1, 0x04, 0x18)

    # Case 4: `ret` idiom -> `jalr x0, x1, 0` when x1 = 0x24 -> keeps x0 == 0, logs rd=0, val=0
    word_ret = i_type(0, rs1=1, funct3=0x0, rd=0, opcode=0x67)
    cpu_ret = ISS([word_ret] + [0] * 10)
    cpu_ret.regs[1] = 0x24

    ret_idiom = cpu_ret.step()
    assert cpu_ret.pc == 0x24
    assert cpu_ret.regs[0] == 0
    assert cpu_ret.regs[1] == 0x24
    assert ret_idiom == (0x00, word_ret, 0, 0, 0x24)


# (name, funct3, rs1_val, rs2_val, expected_taken)
# Executed at PC = 0x10 with offset = +12 -> taken: 0x1C, not taken: 0x14
BRANCH_CASES = [
    ("beq taken",                        0x0, 0x12345678, 0x12345678, True),
    ("beq not taken",                    0x0, 0x12345678, 0x12345679, False),
    ("bne taken",                        0x1, 0x12345678, 0x12345679, True),
    ("bne not taken",                    0x1, 0x12345678, 0x12345678, False),

    # Signed vs. unsigned disagreement pair: rs1 = 0xFFFFFFFF (-1 signed), rs2 = 1
    ("blt taken (-1 < 1 signed)",        0x4, 0xFFFFFFFF, 0x00000001, True),
    ("blt not taken (1 < -1 signed)",    0x4, 0x00000001, 0xFFFFFFFF, False),
    ("bge not taken (-1 >= 1 signed)",   0x5, 0xFFFFFFFF, 0x00000001, False),
    ("bge taken (1 >= -1 signed)",       0x5, 0x00000001, 0xFFFFFFFF, True),
    ("bltu not taken (0xFFFFFFFF < 1)",  0x6, 0xFFFFFFFF, 0x00000001, False),
    ("bltu taken (1 < 0xFFFFFFFF)",      0x6, 0x00000001, 0xFFFFFFFF, True),
    ("bgeu taken (0xFFFFFFFF >= 1)",     0x7, 0xFFFFFFFF, 0x00000001, True),
    ("bgeu not taken (1 >= 0xFFFFFFFF)", 0x7, 0x00000001, 0xFFFFFFFF, False),
]


@pytest.mark.parametrize(
    "name, funct3, a, b, taken",
    BRANCH_CASES,
    ids=[case[0] for case in BRANCH_CASES],
)
def test_branches(name, funct3, a, b, taken):
    word = b_type(12, rs2=2, rs1=1, funct3=funct3)
    imem = [0] * 10
    imem[4] = word  # PC = 0x10
    cpu = ISS(imem, start_pc=0x10)
    cpu.regs[1] = a
    cpu.regs[2] = b

    ret = cpu.step()
    expected_pc = 0x1C if taken else 0x14
    assert cpu.pc == expected_pc
    assert ret == (0x10, word, 0, 0, expected_pc)


# ------------------------------------------------------------------
# 4. Unimplemented Guards & End-to-End Program Tests
# ------------------------------------------------------------------
UNIMPLEMENTED_CASES = [
    # R-type unsupported funct7 (M-extension MUL: funct7=0x01, funct3=0x0)
    r_type(0x01, 2, 1, 0x0, 3),
    # R-type unsupported funct7 on SLL (funct7=0x20 is invalid for SLL)
    r_type(0x20, 2, 1, 0x1, 3),
    # I-type SLLI with invalid funct7=0x20 (imm[11:5]=0x20)
    i_type(0x400 | 1, 1, 0x1, 3),
    # I-type SRLI/SRAI with invalid funct7=0x01
    i_type(0x020 | 1, 1, 0x5, 3),
    # Top-level unsupported opcode: lb x0, 0(x0) (opcode 0x03)
    0x00000003,
    # Unsupported branch funct3=2 (invalid branch encoding)
    b_type(8, 6, 5, 2),
    # Unsupported JALR funct3=1
    i_type(0, 1, 1, 1, opcode=0x67),
    # Unsupported SYSTEM instruction: ebreak (opcode 0x73, non-ecall)
    0x00100073,
]


@pytest.mark.parametrize(
    "word",
    UNIMPLEMENTED_CASES,
    ids=[f"0x{w:08X}" for w in UNIMPLEMENTED_CASES],
)
def test_unimplemented_raises_with_hex_word(word):
    cpu = ISS([word])
    with pytest.raises(NotImplementedError, match=f"0x{word:08X}"):
        cpu.step()


def test_test_loop_asm():
    # Assembled directly from test_loop.asm:
    # 0x00:       addi x5, x0, 1
    # 0x04:       addi x6, x0, 0
    # 0x08:       addi x7, x0, 11
    # 0x0C loop:  bge  x5, x7, exit   (+16 -> 0x1C)
    # 0x10:       add  x6, x6, x5
    # 0x14:       addi x5, x5, 1
    # 0x18:       jal  x0, loop       (-12 -> 0x0C)
    # 0x1C exit:  addi a0, x0, 10     (a0 = x10)
    # 0x20:       ecall
    program = [
        i_type(1, 0, 0x0, 5),         # 0x00: addi x5, x0, 1
        i_type(0, 0, 0x0, 6),         # 0x04: addi x6, x0, 0
        i_type(11, 0, 0x0, 7),        # 0x08: addi x7, x0, 11
        b_type(16, 7, 5, 0x5),        # 0x0C: bge  x5, x7, exit (+16 -> 0x1C)
        r_type(0x00, 5, 6, 0x0, 6),   # 0x10: add  x6, x6, x5
        i_type(1, 5, 0x0, 5),         # 0x14: addi x5, x5, 1
        j_type(-12, 0),               # 0x18: jal  x0, loop (-12 -> 0x0C)
        i_type(10, 0, 0x0, 10),       # 0x1C: addi a0, x0, 10
        0x00000073,                   # 0x20: ecall
    ]
    cpu = ISS(program)
    log = cpu.run()

    assert cpu.halted is True
    assert cpu.regs[0] == 0
    assert cpu.regs[6] == 55   # 1 + 2 + ... + 10 = 55
    assert cpu.regs[5] == 11   # loop exits when x5 == 11
    assert cpu.regs[10] == 10  # a0 == 10

    # 3 init + 10 * (bge + add + addi + jal) + 1 exit bge + addi a0 + ecall = 46 instructions
    assert len(log) == 46

    # First iteration: bge at 0x0C not taken -> 0x10; jal x0, -12 at 0x18 -> 0x0C (rd=0, val=0)
    assert log[3]  == (0x0C, b_type(16, 7, 5, 0x5), 0, 0, 0x10)
    assert log[6]  == (0x18, j_type(-12, 0),        0, 0, 0x0C)

    # Exit iteration (x5 == 11): bge at 0x0C taken -> 0x1C, followed by addi a0 and ecall
    assert log[43] == (0x0C, b_type(16, 7, 5, 0x5), 0,  0, 0x1C)
    assert log[44] == (0x1C, i_type(10, 0, 0x0, 10), 10, 10, 0x20)
    assert log[45] == (0x20, 0x00000073,             0,  0, 0x24)


def test_loop_sum_and_retire_log():
    program = [
        0x00100293,  # 0x00: addi x5, x0, 1
        0x00000313,  # 0x04: addi x6, x0, 0
        0x00B00393,  # 0x08: addi x7, x0, 11
        0x0072C463,  # 0x0C: blt  x5, x7, +8   (skips nop at 0x10 -> 0x14)
        0x00000013,  # 0x10: nop               (never executed if branch works!)
        0x00530333,  # 0x14: add  x6, x6, x5
        0x00128293,  # 0x18: addi x5, x5, 1
        0xFE72C8E3,  # 0x1C: blt  x5, x7, -16  (loops back to 0x0C)
        0x00A00513,  # 0x20: addi x10, x0, 10
        0x00000073,  # 0x24: ecall
    ]
    cpu = ISS(program)
    log = cpu.run()

    assert cpu.halted is True
    assert cpu.regs[6] == 55   # 1 + 2 + ... + 10 = 55
    assert cpu.regs[5] == 11   # counter stops at 11
    assert cpu.regs[10] == 10  # a0 = 10 before ecall
    assert len(log) == 45

    assert all(entry.pc != 0x10 for entry in log)

    assert log[3]  == (0x0C, 0x0072C463,  0,  0, 0x14)
    assert log[6]  == (0x1C, 0xFE72C8E3,  0,  0, 0x0C)
    assert log[42] == (0x1C, 0xFE72C8E3,  0,  0, 0x20)
    assert log[43] == (0x20, 0x00A00513, 10, 10, 0x24)
    assert log[44] == (0x24, 0x00000073,  0,  0, 0x28)


def test_x0_write_convention_and_signed_blt():
    program = [
        0x06300013,  # 0x00: addi x0, x0, 99
        0xFFF00293,  # 0x04: addi x5, x0, -1
        0x00100313,  # 0x08: addi x6, x0, 1
        0x0062C463,  # 0x0C: blt  x5, x6, +8
        0x00100393,  # 0x10: addi x7, x0, 1
        0x00000073,  # 0x14: ecall
    ]
    cpu = ISS(program)
    log = cpu.run()

    assert cpu.regs[0] == 0
    assert log[0] == (0x00, 0x06300013, 0, 0, 0x04)
    assert cpu.regs[5] == 0xFFFFFFFF
    assert cpu.regs[7] == 0


def test_max_steps_stops_infinite_loop():
    program = [
        0xFFF00293,  # addi x5, x0, -1
        0x0002C063,  # blt  x5, x0, 0
    ]
    cpu = ISS(program)
    with pytest.raises(RuntimeError, match="max_steps=10"):
        cpu.run(max_steps=10)

# Test if the alu_ref matches with the iss
R_TYPE_ALU_OPS = [
    ("ADD",  0x00, 0x0),
    ("SUB",  0x20, 0x0),
    ("SLL",  0x00, 0x1),
    ("SLT",  0x00, 0x2),
    ("SLTU", 0x00, 0x3),
    ("XOR",  0x00, 0x4),
    ("SRL",  0x00, 0x5),
    ("SRA",  0x20, 0x5),
    ("OR",   0x00, 0x6),
    ("AND",  0x00, 0x7),
]


@pytest.mark.parametrize(
    "name, funct7, funct3",
    R_TYPE_ALU_OPS,
    ids=[op[0] for op in R_TYPE_ALU_OPS],
)
def test_iss_matches_alu_ref(name, funct7, funct3):
    rng = random.Random(2026)
    alu_op = ((funct7 >> 5) << 3) | funct3
    word = r_type(funct7, rs2=2, rs1=1, funct3=funct3, rd=3)

    # Include edge-case pairs alongside 50 random 32-bit pairs
    pairs = [
        (0x00000000, 0x00000000),
        (0x80000000, 0x00000001),
        (0xFFFFFFFF, 0x0000001F),
        (0x80000000, 0x7FFFFFFF),
        (0x7FFFFFFF, 0x80000000),
    ] + [(rng.getrandbits(32), rng.getrandbits(32)) for _ in range(50)]

    for a, b in pairs:
        cpu = ISS([word])
        cpu.regs[1] = a
        cpu.regs[2] = b
        cpu.step()

        expected = alu_ref(alu_op, a, b)
        assert cpu.regs[3] == expected, (
            f"{name} mismatch for a=0x{a:08X}, b=0x{b:08X}: "
            f"ISS=0x{cpu.regs[3]:08X}, alu_ref=0x{expected:08X}"
        )