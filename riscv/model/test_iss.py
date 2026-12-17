from pathlib import Path
import random
import pytest
from riscv_decode import imm_s, imm_b, imm_j
from riscv_encode import r_type, i_type, s_type, b_type, u_type, j_type
from alu_ref import alu_ref
from gen_dmem_vectors import DmemRef, MEM_BYTES
from iss import ISS, RetireEntry
from write_mem import TEST_LOAD_STORE, TEST_LOOP_ASM


# ------------------------------------------------------------------
# 1. Encoder Sanity Checks & Exhaustive/Boundary Round-Trips
# ------------------------------------------------------------------
def test_encoding_helpers():
    assert r_type(0, 5, 6, 0, 6) == 0x00530333       # add x6, x6, x5
    assert i_type(-1, 0, 0, 5) == 0xFFF00293         # addi x5, x0, -1
    assert s_type(12, 5, 2, 2) == 0x00512623         # sw x5, 12(x2)
    assert b_type(-16, 7, 5, 4) == 0xFE72C8E3        # blt x5, x7, -16
    assert b_type(8, 7, 5, 4) == 0x0072C463          # blt x5, x7, +8
    assert j_type(-12, 0) == 0xFF5FF06F              # jal x0, -12
    assert u_type(0x80000, 1, 0x37) == 0x800000B7    # lui x1, 0x80000


def test_s_type_round_trip():
    # Every valid 12-bit signed offset in [-2048, 2047]
    for off in range(-2048, 2048):
        word = s_type(off, rs2=5, rs1=2, funct3=2)
        assert imm_s(word) == off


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
# 2. R-type & I-type ALU Table + alu_ref Cross-Check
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
    assert ret == RetireEntry(0x00, word, 1, expected, 0x04)


def test_auipc_nonzero_pc_negative_imm():
    word = u_type(0xFFFFF, rd=2, opcode=0x17)
    imem = [0] * 0x801
    imem[0x800] = word
    cpu = ISS(imem)
    cpu.pc = 0x2000

    ret = cpu.step()
    assert cpu.regs[2] == 0x1000  # 0x2000 + (-0x1000) = 0x1000
    assert cpu.pc == 0x2004
    assert ret == RetireEntry(0x2000, word, 2, 0x1000, 0x2004)


def test_jal_forward_backward_and_x0():
    # Forward JAL from PC=0x00 (+12 -> 0x0C) writing link (0x04) to x1
    fwd_word = j_type(12, rd=1)
    cpu = ISS([fwd_word, 0, 0, 0])
    ret_fwd = cpu.step()
    assert cpu.regs[1] == 0x04
    assert cpu.pc == 0x0C
    assert ret_fwd == RetireEntry(0x00, fwd_word, 1, 0x04, 0x0C)

    # Backward JAL from PC=0x10 (-8 -> 0x08) writing link (0x14) to x1
    bwd_word = j_type(-8, rd=1)
    imem = [0] * 8
    imem[4] = bwd_word  # index 4 -> PC = 0x10
    cpu_bwd = ISS(imem, start_pc=0x10)
    ret_bwd = cpu_bwd.step()
    assert cpu_bwd.regs[1] == 0x14
    assert cpu_bwd.pc == 0x08
    assert ret_bwd == RetireEntry(0x10, bwd_word, 1, 0x14, 0x08)

    # JAL with rd = x0: must keep x0 == 0 and retire (rd=0, rd_value=0)
    x0_word = j_type(8, rd=0)
    cpu_x0 = ISS([x0_word, 0, 0])
    ret_x0 = cpu_x0.step()
    assert cpu_x0.regs[0] == 0
    assert ret_x0 == RetireEntry(0x00, x0_word, 0, 0, 0x08)


def test_jalr():
    # Case 1: `jalr x1, x1, 0` at PC=0x08 when x1=0x20
    word_same = i_type(0, rs1=1, funct3=0x0, rd=1, opcode=0x67)
    imem = [0] * 16
    imem[2] = word_same  # PC = 0x08
    cpu = ISS(imem, start_pc=0x08)
    cpu.regs[1] = 0x20

    ret = cpu.step()
    assert cpu.pc == 0x20
    assert cpu.regs[1] == 0x0C
    assert ret == RetireEntry(0x08, word_same, 1, 0x0C, 0x20)

    # Case 2: Odd target -> x1 = 0x11, imm = 0 gives next_pc = 0x10 (LSB cleared)
    word_odd = i_type(0, rs1=1, funct3=0x0, rd=2, opcode=0x67)
    cpu_odd = ISS([word_odd])
    cpu_odd.regs[1] = 0x11

    ret_odd = cpu_odd.step()
    assert cpu_odd.pc == 0x10
    assert cpu_odd.regs[2] == 0x04
    assert ret_odd == RetireEntry(0x00, word_odd, 2, 0x04, 0x10)

    # Case 3: Non-zero immediate -> `jalr x1, x2, 8` when x2 = 0x10 -> next_pc = 0x18
    word_offset = i_type(8, rs1=2, funct3=0x0, rd=1, opcode=0x67)
    cpu_off = ISS([word_offset] + [0] * 7)
    cpu_off.regs[2] = 0x10

    ret_off = cpu_off.step()
    assert cpu_off.pc == 0x18
    assert cpu_off.regs[1] == 0x04
    assert cpu_off.regs[2] == 0x10
    assert ret_off == RetireEntry(0x00, word_offset, 1, 0x04, 0x18)

    # Case 4: `ret` idiom -> `jalr x0, x1, 0` when x1 = 0x24 -> keeps x0 == 0, logs rd=0, val=0
    word_ret = i_type(0, rs1=1, funct3=0x0, rd=0, opcode=0x67)
    cpu_ret = ISS([word_ret] + [0] * 10)
    cpu_ret.regs[1] = 0x24

    ret_idiom = cpu_ret.step()
    assert cpu_ret.pc == 0x24
    assert cpu_ret.regs[0] == 0
    assert cpu_ret.regs[1] == 0x24
    assert ret_idiom == RetireEntry(0x00, word_ret, 0, 0, 0x24)


BRANCH_CASES = [
    ("beq taken",                        0x0, 0x12345678, 0x12345678, True),
    ("beq not taken",                    0x0, 0x12345678, 0x12345679, False),
    ("bne taken",                        0x1, 0x12345678, 0x12345679, True),
    ("bne not taken",                    0x1, 0x12345678, 0x12345678, False),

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
    assert ret == RetireEntry(0x10, word, 0, 0, expected_pc)


# ------------------------------------------------------------------
# 4. Data Memory: Loads, Stores, Endianness, Sign Extension & Alignment
# ------------------------------------------------------------------
def test_sw_and_subword_loads_little_endian():
    # Store 0xDEADBEEF at address 0x100 (base x1=0x104, imm=-4), then read back via
    # LW, LH, LHU, LB, LBU across little-endian byte lanes:
    #   0x100: 0xEF (-17 signed)
    #   0x101: 0xBE (-66 signed)
    #   0x102: 0xAD (-83 signed)
    #   0x103: 0xDE (-34 signed)
    program = [
        s_type(-4, rs2=2, rs1=1, funct3=0x2),               # 0x00: sw  x2, -4(x1) -> [0x100]=0xDEADBEEF
        i_type(-4, rs1=1, funct3=0x2, rd=3,  opcode=0x03),  # 0x04: lw  x3, -4(x1) -> 0xDEADBEEF
        i_type(-4, rs1=1, funct3=0x0, rd=4,  opcode=0x03),  # 0x08: lb  x4, -4(x1) -> 0xFFFFFFEF
        i_type(-4, rs1=1, funct3=0x4, rd=5,  opcode=0x03),  # 0x0C: lbu x5, -4(x1) -> 0x000000EF
        i_type(-3, rs1=1, funct3=0x0, rd=6,  opcode=0x03),  # 0x10: lb  x6, -3(x1) -> 0xFFFFFFBE
        i_type(-3, rs1=1, funct3=0x4, rd=7,  opcode=0x03),  # 0x14: lbu x7, -3(x1) -> 0x000000BE
        i_type(-4, rs1=1, funct3=0x1, rd=8,  opcode=0x03),  # 0x18: lh  x8, -4(x1) -> 0xFFFFBEEF
        i_type(-4, rs1=1, funct3=0x5, rd=9,  opcode=0x03),  # 0x1C: lhu x9, -4(x1) -> 0x0000BEEF
        i_type(-2, rs1=1, funct3=0x1, rd=11, opcode=0x03),  # 0x20: lh  x11,-2(x1) -> 0xFFFFDEAD
        i_type(-2, rs1=1, funct3=0x5, rd=12, opcode=0x03),  # 0x24: lhu x12,-2(x1) -> 0x0000DEAD
        0x00000073,                                         # 0x28: ecall
    ]
    cpu = ISS(program)
    cpu.regs[1] = 0x104
    cpu.regs[2] = 0xDEADBEEF
    log = cpu.run()

    # Verify little-endian byte storage in dmem
    assert cpu.dmem[0x100] == 0xEF
    assert cpu.dmem[0x101] == 0xBE
    assert cpu.dmem[0x102] == 0xAD
    assert cpu.dmem[0x103] == 0xDE

    # Verify loaded register values
    assert cpu.regs[3]  == 0xDEADBEEF
    assert cpu.regs[4]  == 0xFFFFFFEF
    assert cpu.regs[5]  == 0x000000EF
    assert cpu.regs[6]  == 0xFFFFFFBE
    assert cpu.regs[7]  == 0x000000BE
    assert cpu.regs[8]  == 0xFFFFBEEF
    assert cpu.regs[9]  == 0x0000BEEF
    assert cpu.regs[11] == 0xFFFFDEAD
    assert cpu.regs[12] == 0x0000DEAD

    # Verify store vs. load RetireEntry fields (mem_we, mem_addr, mem_data)
    assert log[0] == RetireEntry(0x00, program[0], 0, 0,          0x04, 1, 0x100, 0xDEADBEEF)
    assert log[1] == RetireEntry(0x04, program[1], 3, 0xDEADBEEF, 0x08, 0, 0,     0)


def test_sb_sh_partial_overwrites_and_positive_sign_ext():
    # Start with 0xFFFFFFFF at 0x200, overwrite middle bytes using SH and SB,
    # and check positive sign extension (MSB=0) on LB and LH, plus load to x0.
    program = [
        s_type(0, rs2=2, rs1=1, funct3=0x2),               # 0x00: sw x2, 0(x1) -> 0xFFFFFFFF
        s_type(2, rs2=3, rs1=1, funct3=0x1),               # 0x04: sh x3, 2(x1) -> [0x202..203] = 0x1234
        s_type(1, rs2=4, rs1=1, funct3=0x0),               # 0x08: sb x4, 1(x1) -> [0x201] = 0x7A
        i_type(0, rs1=1, funct3=0x2, rd=5, opcode=0x03),   # 0x0C: lw x5, 0(x1) -> 0x12347AFF
        i_type(1, rs1=1, funct3=0x0, rd=6, opcode=0x03),   # 0x10: lb x6, 1(x1) -> 0x0000007A (positive)
        i_type(2, rs1=1, funct3=0x1, rd=7, opcode=0x03),   # 0x14: lh x7, 2(x1) -> 0x00001234 (positive)
        i_type(8, rs1=1, funct3=0x2, rd=8, opcode=0x03),   # 0x18: lw x8, 8(x1) -> 0x00000000 (uninitialized)
        i_type(0, rs1=1, funct3=0x2, rd=0, opcode=0x03),   # 0x1C: lw x0, 0(x1) -> x0 stays 0, logs rd=0,val=0
        0x00000073,                                        # 0x20: ecall
    ]
    cpu = ISS(program)
    cpu.regs[1] = 0x200
    cpu.regs[2] = 0xFFFFFFFF
    cpu.regs[3] = 0xABCD1234  # SH must mask to 0x1234
    cpu.regs[4] = 0x9988777A  # SB must mask to 0x7A
    log = cpu.run()

    assert cpu.regs[5] == 0x12347AFF
    assert cpu.regs[6] == 0x0000007A
    assert cpu.regs[7] == 0x00001234
    assert cpu.regs[8] == 0x00000000
    assert cpu.regs[0] == 0

    # SH and SB must log masked mem_data (0x1234 and 0x7A)
    assert log[1] == RetireEntry(0x04, program[1], 0, 0, 0x08, 1, 0x202, 0x00001234)
    assert log[2] == RetireEntry(0x08, program[2], 0, 0, 0x0C, 1, 0x201, 0x0000007A)
    # Load targeting x0 must log rd=0, rd_value=0
    assert log[7] == RetireEntry(0x1C, program[7], 0, 0, 0x20, 0, 0, 0)


# (name, funct3, addr, expected)
LOAD_EXTENSION_TABLE = [
    ("lb  addr=0 (0x01 -> sign)",   0x0, 0, 0x00000001),
    ("lb  addr=1 (0x7F -> sign)",   0x0, 1, 0x0000007F),
    ("lb  addr=2 (0xFF -> sign)",   0x0, 2, 0xFFFFFFFF),
    ("lb  addr=3 (0x80 -> sign)",   0x0, 3, 0xFFFFFF80),
    ("lbu addr=0 (0x01 -> zero)",   0x4, 0, 0x00000001),
    ("lbu addr=1 (0x7F -> zero)",   0x4, 1, 0x0000007F),
    ("lbu addr=2 (0xFF -> zero)",   0x4, 2, 0x000000FF),
    ("lbu addr=3 (0x80 -> zero)",   0x4, 3, 0x00000080),
    ("lh  addr=0 (0x7F01 -> sign)", 0x1, 0, 0x00007F01),
    ("lh  addr=2 (0x80FF -> sign)", 0x1, 2, 0xFFFF80FF),
    ("lhu addr=0 (0x7F01 -> zero)", 0x5, 0, 0x00007F01),
    ("lhu addr=2 (0x80FF -> zero)", 0x5, 2, 0x000080FF),
]


@pytest.mark.parametrize(
    "name, funct3, addr, expected",
    LOAD_EXTENSION_TABLE,
    ids=[row[0] for row in LOAD_EXTENSION_TABLE],
)
def test_load_sign_and_zero_extension_table(name, funct3, addr, expected):
    word = i_type(addr, rs1=0, funct3=funct3, rd=3, opcode=0x03)
    cpu = ISS([word])
    cpu.dmem = {0: 0x01, 1: 0x7F, 2: 0xFF, 3: 0x80}

    ret = cpu.step()
    assert cpu.regs[3] == expected
    assert ret == RetireEntry(0x00, word, 3, expected, 0x04, 0, 0, 0)


@pytest.mark.parametrize(
    "name, word, addr",
    [
        ("lh odd addr",   i_type(1, rs1=1, funct3=0x1, rd=2, opcode=0x03), 0x101),
        ("lhu odd addr",  i_type(3, rs1=1, funct3=0x5, rd=2, opcode=0x03), 0x103),
        ("lw mod 4 == 1", i_type(1, rs1=1, funct3=0x2, rd=2, opcode=0x03), 0x101),
        ("lw mod 4 == 2", i_type(2, rs1=1, funct3=0x2, rd=2, opcode=0x03), 0x102),
        ("lw mod 4 == 3", i_type(3, rs1=1, funct3=0x2, rd=2, opcode=0x03), 0x103),
        ("sh odd addr",   s_type(1, rs2=2, rs1=1, funct3=0x1),             0x101),
        ("sw mod 4 == 2", s_type(2, rs2=2, rs1=1, funct3=0x2),             0x102),
    ],
    ids=lambda x: x if isinstance(x, str) else None,
)
def test_misaligned_memory_raises_value_error(name, word, addr):
    cpu = ISS([word])
    cpu.regs[1] = 0x100
    cpu.regs[2] = 0xCAFEBABE
    with pytest.raises(ValueError, match=f"0x{addr:08X}"):
        cpu.step()
    assert cpu.dmem == {}  # Misaligned store must not partially mutate memory

def test_iss_matches_dmem_ref():
    """Stateful cross-check of ISS vs. DmemRef across random aligned stores and loads."""
    rng = random.Random(2026)
    ref = DmemRef(mem_bytes=MEM_BYTES)
    cpu = ISS([0])  # Single-slot imem overwritten per step

    # Small hotspot pool (64 bytes) guarantees frequent byte/halfword/word overlaps,
    # while full-range addresses exercise the rest of the 4 KB RAM.
    hot_base = rng.randrange(0, MEM_BYTES - 64, 4)

    for step_idx in range(300):
        use_hot = rng.random() < 0.70

        if rng.random() < 0.45:
            # Aligned STORE: SB (0x0), SH (0x1), SW (0x2)
            fn = rng.choice((0x0, 0x1, 0x2))
            align = 1 if fn == 0x0 else (2 if fn == 0x1 else 4)
            addr = (
                rng.randrange(hot_base, hot_base + 64, align)
                if use_hot
                else rng.randrange(0, MEM_BYTES, align)
            )
            off = rng.randrange(-2048, 2048)
            base = (addr - off) & 0xFFFFFFFF
            wdata = rng.getrandbits(32)
            mask = 0xFF if fn == 0x0 else (0xFFFF if fn == 0x1 else 0xFFFFFFFF)

            word = s_type(off, rs2=2, rs1=1, funct3=fn)
            cpu.imem[0] = word
            cpu.pc = 0
            cpu.regs[1] = base
            cpu.regs[2] = wdata

            ret = cpu.step()
            ref.store(fn, addr, wdata)

            assert ret == RetireEntry(0x00, word, 0, 0, 0x04, 1, addr, wdata & mask), (
                f"Step {step_idx}: store RetireEntry mismatch at addr=0x{addr:08X} (funct3={fn})"
            )
        else:
            # Aligned LOAD: LB (0x0), LH (0x1), LW (0x2), LBU (0x4), LHU (0x5)
            fn = rng.choice((0x0, 0x1, 0x2, 0x4, 0x5))
            align = 1 if fn in (0x0, 0x4) else (2 if fn in (0x1, 0x5) else 4)
            addr = (
                rng.randrange(hot_base, hot_base + 64, align)
                if use_hot
                else rng.randrange(0, MEM_BYTES, align)
            )
            off = rng.randrange(-2048, 2048)
            base = (addr - off) & 0xFFFFFFFF

            word = i_type(off, rs1=1, funct3=fn, rd=3, opcode=0x03)
            cpu.imem[0] = word
            cpu.pc = 0
            cpu.regs[1] = base
            cpu.regs[3] = 0xDEADBEEF  # Poison rd before load

            ret = cpu.step()
            expected = ref.load(fn, addr)

            assert cpu.regs[3] == expected, (
                f"Step {step_idx}: load mismatch for funct3=0x{fn:X} at addr=0x{addr:08X}: "
                f"ISS=0x{cpu.regs[3]:08X}, DmemRef=0x{expected:08X}"
            )
            assert ret == RetireEntry(0x00, word, 3, expected, 0x04, 0, 0, 0)

    # Final byte-for-byte RAM state check across the entire 4 KB range
    for byte_addr in range(MEM_BYTES):
        assert cpu.dmem.get(byte_addr, 0) == ref.dmem.get(byte_addr, 0), (
            f"Final dmem byte mismatch at 0x{byte_addr:04X}"
        )
        
# ------------------------------------------------------------------
# 5. Unimplemented Guards & End-to-End Program Tests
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
    # Top-level unsupported opcode: FENCE (opcode 0x0F)
    0x0000000F,
    # Unsupported LOAD funct3=3 (LD in RV64I, invalid in RV32I)
    i_type(0, 1, 0x3, 2, opcode=0x03),
    # Unsupported STORE funct3=3 (SD in RV64I, invalid in RV32I)
    s_type(0, 2, 1, 0x3),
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
    assert cpu.regs[6] == 55
    assert cpu.regs[5] == 11
    assert cpu.regs[10] == 10
    assert len(log) == 46

    assert log[3]  == RetireEntry(0x0C, b_type(16, 7, 5, 0x5),  0,  0, 0x10)
    assert log[6]  == RetireEntry(0x18, j_type(-12, 0),         0,  0, 0x0C)
    assert log[43] == RetireEntry(0x0C, b_type(16, 7, 5, 0x5),  0,  0, 0x1C)
    assert log[44] == RetireEntry(0x1C, i_type(10, 0, 0x0, 10), 10, 10, 0x20)
    assert log[45] == RetireEntry(0x20, 0x00000073,             0,  0, 0x24)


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
    assert cpu.regs[6] == 55
    assert cpu.regs[5] == 11
    assert cpu.regs[10] == 10
    assert len(log) == 45

    assert all(entry.pc != 0x10 for entry in log)

    assert log[3]  == RetireEntry(0x0C, 0x0072C463,  0,  0, 0x14)
    assert log[6]  == RetireEntry(0x1C, 0xFE72C8E3,  0,  0, 0x0C)
    assert log[42] == RetireEntry(0x1C, 0xFE72C8E3,  0,  0, 0x20)
    assert log[43] == RetireEntry(0x20, 0x00A00513, 10, 10, 0x24)
    assert log[44] == RetireEntry(0x24, 0x00000073,  0,  0, 0x28)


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
    assert log[0] == RetireEntry(0x00, 0x06300013, 0, 0, 0x04)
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

def test_load_store_program():
    """End-to-end bootable load/store program shared directly with RTL via write_mem.py."""
    cpu = ISS(TEST_LOAD_STORE)
    log = cpu.run()

    assert cpu.halted is True
    assert len(log) == 43
    assert cpu.regs[0] == 0

    # Part A: 0xDEADBEEF stored at 0x100 and loaded across all little-endian lanes
    assert cpu.regs[3]  == 0xDEADBEEF
    assert cpu.regs[4]  == 0xFFFFFFEF
    assert cpu.regs[5]  == 0x000000EF
    assert cpu.regs[6]  == 0xFFFFFFBE
    assert cpu.regs[7]  == 0x000000BE
    assert cpu.regs[8]  == 0xFFFFBEEF
    assert cpu.regs[9]  == 0x0000BEEF
    assert cpu.regs[11] == 0xFFFFDEAD
    assert cpu.regs[12] == 0x0000DEAD

    # Part B: Partial SH/SB lane overwrites at 0x200 -> 0x12347AFF
    assert cpu.regs[15] == 0x12347AFF
    assert cpu.regs[16] == 0x0000007A
    assert cpu.regs[17] == 0x00001234
    assert cpu.regs[18] == 0x00000000

    # Part C: 12-row sign/zero-extension table on 0x80FF7F01 at 0x000
    assert cpu.regs[19] == 0x00000001
    assert cpu.regs[20] == 0x0000007F
    assert cpu.regs[21] == 0xFFFFFFFF
    assert cpu.regs[22] == 0xFFFFFF80
    assert cpu.regs[23] == 0x00000001
    assert cpu.regs[24] == 0x0000007F
    assert cpu.regs[25] == 0x000000FF
    assert cpu.regs[26] == 0x00000080
    assert cpu.regs[27] == 0x00007F01
    assert cpu.regs[28] == 0xFFFF80FF
    assert cpu.regs[29] == 0x00007F01
    assert cpu.regs[30] == 0x000080FF

    # Spot-check store RetireEntry masking (SW, SH, SB) and load to x0
    assert log[3]  == RetireEntry(0x0C, TEST_LOAD_STORE[3],  0, 0, 0x10, 1, 0x100, 0xDEADBEEF)
    assert log[20] == RetireEntry(0x50, TEST_LOAD_STORE[20], 0, 0, 0x54, 1, 0x202, 0x00001234)
    assert log[21] == RetireEntry(0x54, TEST_LOAD_STORE[21], 0, 0, 0x58, 1, 0x201, 0x0000007A)
    assert log[26] == RetireEntry(0x68, TEST_LOAD_STORE[26], 0, 0, 0x6C, 0, 0,     0)
    
# ------------------------------------------------------------------
# 6. Test Vector Top Test
# ------------------------------------------------------------------
def _load_hex_mem(path: Path) -> list[int]:
    """Parse whitespace-separated 32-bit hex words from a Verilog .mem file."""
    words: list[int] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("//")[0].split("#")[0].strip()
        if not line:
            continue
        for token in line.split():
            if token.startswith("@"):
                continue
            words.append(int(token, 16) & 0xFFFFFFFF)
    return words


def test_vector_top_on_iss():
    mem_path = Path(__file__).resolve().parent.parent / "tb" / "test_vector_top.mem"
    words = _load_hex_mem(mem_path)
    assert len(words) == 56

    cpu = ISS(words)
    log: list[RetireEntry] = []
    max_steps = 1000

    for _ in range(max_steps):
        entry = cpu.step()
        log.append(entry)
        if entry.next_pc == 0:
            break
    else:
        pytest.fail(f"Program did not return to next_pc == 0 within {max_steps} steps (last PC=0x{cpu.pc:08X})")

    # 1. Instruction count & final register state
    assert len(log) == 400
    assert cpu.regs[10] == 1     # a0: (71 * 32 + 53 == 2325) -> 1
    assert cpu.regs[5]  == 53    # t0 (x5): rem
    assert cpu.regs[6]  == 2325  # t1 (x6): multiply(b, div) + rem
    assert cpu.regs[7]  == 0     # t2 (x7): 2325 - 2325
    assert cpu.regs[2]  == 0     # sp (x2): restored by `addi sp, sp, 32`
    assert cpu.regs[8]  == 0     # s0 (x8): callee-saved, restored
    assert cpu.regs[9]  == 0     # s1 (x9): callee-saved, restored
    assert cpu.regs[18] == 0     # s2 (x18): callee-saved, restored

    # 2. Stack memory check at 0xFFFFFFEC (12(sp) when sp == 0xFFFFFFE0)
    rem_word = sum(cpu.dmem.get(0xFFFFFFEC + i, 0) << (8 * i) for i in range(4))
    assert rem_word == 53
    assert cpu._read_mem(0xFFFFFFEC, 4) == 53

    # 3. Final retired instruction: `jalr zero, ra, 0` at word 33 (PC = 0x84)
    last = log[-1]
    assert last.pc == 0x84
    assert last.instr == words[33]
    assert (last.instr & 0x7F) == 0x67  # JALR opcode
    assert last == RetireEntry(0x84, words[33], 0, 0, 0x00, 0, 0, 0)

def test_vector_top_rtl_on_iss():
    mem_path = Path(__file__).resolve().parent.parent / "tb" / "test_vector_top_rtl.mem"
    words = _load_hex_mem(mem_path)
    assert len(words) == 57

    cpu = ISS(words)
    log: list[RetireEntry] = []
    max_steps = 1000

    for _ in range(max_steps):
        entry = cpu.step()
        log.append(entry)
        if entry.next_pc == 0:
            break
    else:
        pytest.fail(f"Program did not return to next_pc == 0 within {max_steps} steps (last PC=0x{cpu.pc:08X})")

    # 1. Instruction count & final register state
    assert len(log) == 401
    assert cpu.regs[10] == 1       # a0: (71 * 32 + 53 == 2325) -> 1
    assert cpu.regs[5]  == 53      # t0 (x5): rem
    assert cpu.regs[6]  == 2325    # t1 (x6): multiply(b, div) + rem
    assert cpu.regs[7]  == 0       # t2 (x7): 2325 - 2325
    assert cpu.regs[2]  == 0x1000  # sp (x2): restored to top of 4 KB Data RAM
    assert cpu.regs[8]  == 0       # s0 (x8): callee-saved, restored
    assert cpu.regs[9]  == 0       # s1 (x9): callee-saved, restored
    assert cpu.regs[18] == 0       # s2 (x18): callee-saved, restored

    # 2. Verify every Data RAM byte touched stays inside 4 KB (0x000..0xFFF)
    assert all(0x000 <= addr <= 0xFFF for addr in cpu.dmem)
    assert cpu._read_mem(0x00000FEC, 4) == 53  # 12(sp) when sp == 0x0FE0

    # 3. Final retired instruction: `jalr zero, ra, 0` at word 34 (PC = 0x88)
    last = log[-1]
    assert last == RetireEntry(0x88, words[34], 0, 0, 0x00, 0, 0, 0)