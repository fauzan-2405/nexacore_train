import pytest
from iss import ISS


def r_type(funct7, rs2, rs1, funct3, rd, opcode=0x33):
    return (funct7 << 25) | (rs2 << 20) | (rs1 << 15) | (funct3 << 12) | (rd << 7) | opcode


def i_type(imm, rs1, funct3, rd, opcode=0x13):
    return ((imm & 0xFFF) << 20) | (rs1 << 15) | (funct3 << 12) | (rd << 7) | opcode


def test_encoding_helpers():
    assert r_type(0, 5, 6, 0, 6) == 0x00530333   # add x6, x6, x5
    assert i_type(-1, 0, 0, 5) == 0xFFF00293     # addi x5, x0, -1


# (name, instruction word, x1 value, x2 value, expected x3)
# (name, instruction word, x1 value, x2 value, expected x3)
ALU_CASES = [
    # --- R-type (opcode 0x33): Complete 20-cell table + extra edge cases ---
    ("add 0x80000000 + 1",         r_type(0x00, 2, 1, 0x0, 3), 0x80000000, 0x00000001, 0x80000001),
    ("add wrap 0xFFFFFFFF + 0x1F", r_type(0x00, 2, 1, 0x0, 3), 0xFFFFFFFF, 0x0000001F, 0x0000001E),
    ("add wrap 0xFFFFFFFF + 1",    r_type(0x00, 2, 1, 0x0, 3), 0xFFFFFFFF, 0x00000001, 0x00000000),
    ("add signed overflow",        r_type(0x00, 2, 1, 0x0, 3), 0x7FFFFFFF, 0x00000001, 0x80000000),

    ("sub underflow",              r_type(0x20, 2, 1, 0x0, 3), 0x80000000, 0x00000001, 0x7FFFFFFF),
    ("sub wrap",                   r_type(0x20, 2, 1, 0x0, 3), 0xFFFFFFFF, 0x0000001F, 0xFFFFFFE0),

    ("sll shift out msb",          r_type(0x00, 2, 1, 0x1, 3), 0x80000000, 0x00000001, 0x00000000),
    ("sll 0xFFFFFFFF by 31",       r_type(0x00, 2, 1, 0x1, 3), 0xFFFFFFFF, 0x0000001F, 0x80000000),
    ("sll ignores upper rs2 bits", r_type(0x00, 2, 1, 0x1, 3), 0x00000001, 0xFFFFFF20, 0x00000001),

    ("slt 0x80000000 < 1",         r_type(0x00, 2, 1, 0x2, 3), 0x80000000, 0x00000001, 0x00000001),
    ("slt 0xFFFFFFFF < 0x1F",      r_type(0x00, 2, 1, 0x2, 3), 0xFFFFFFFF, 0x0000001F, 0x00000001),
    ("slt signed false",           r_type(0x00, 2, 1, 0x2, 3), 0x00000001, 0xFFFFFFFF, 0x00000000),

    ("sltu 0x80000000 < 1",        r_type(0x00, 2, 1, 0x3, 3), 0x80000000, 0x00000001, 0x00000000),
    ("sltu 0xFFFFFFFF < 0x1F",     r_type(0x00, 2, 1, 0x3, 3), 0xFFFFFFFF, 0x0000001F, 0x00000000),
    ("sltu unsigned true",         r_type(0x00, 2, 1, 0x3, 3), 0x00000001, 0x80000000, 0x00000001),

    ("xor 0x80000000 ^ 1",         r_type(0x00, 2, 1, 0x4, 3), 0x80000000, 0x00000001, 0x80000001),
    ("xor 0xFFFFFFFF ^ 0x1F",      r_type(0x00, 2, 1, 0x4, 3), 0xFFFFFFFF, 0x0000001F, 0xFFFFFFE0),

    ("srl 0x80000000 by 1",        r_type(0x00, 2, 1, 0x5, 3), 0x80000000, 0x00000001, 0x40000000),
    ("srl 0xFFFFFFFF by 31",       r_type(0x00, 2, 1, 0x5, 3), 0xFFFFFFFF, 0x0000001F, 0x00000001),

    ("sra 0x80000000 by 1",        r_type(0x20, 2, 1, 0x5, 3), 0x80000000, 0x00000001, 0xC0000000),
    ("sra 0xFFFFFFFF by 31",       r_type(0x20, 2, 1, 0x5, 3), 0xFFFFFFFF, 0x0000001F, 0xFFFFFFFF),

    ("or 0x80000000 | 1",          r_type(0x00, 2, 1, 0x6, 3), 0x80000000, 0x00000001, 0x80000001),
    ("or 0xFFFFFFFF | 0x1F",       r_type(0x00, 2, 1, 0x6, 3), 0xFFFFFFFF, 0x0000001F, 0xFFFFFFFF),

    ("and 0x80000000 & 1",         r_type(0x00, 2, 1, 0x7, 3), 0x80000000, 0x00000001, 0x00000000),
    ("and 0xFFFFFFFF & 0x1F",      r_type(0x00, 2, 1, 0x7, 3), 0xFFFFFFFF, 0x0000001F, 0x0000001F),

    # --- I-type ALU (opcode 0x13): rd=x3, rs1=x1 (or x0 for bit-30 check) ---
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


def test_addi_bit30_writes_x1():
    # Explicit check for `addi x1, x0, 1024` (imm=0x400 sets inst[30]=1, i.e., funct7=0x20)
    word = i_type(1024, 0, 0x0, 1)
    cpu = ISS([word])
    cpu.step()
    assert cpu.regs[1] == 1024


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
    # Unsupported branch funct3: beq x5, x6, +8 (opcode 0x63, funct3 0x0)
    0x00628463,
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

    # Verify the NOP at 0x10 was skipped every single time
    assert all(entry.pc != 0x10 for entry in log)

    # Verify key retire log entries: (pc, instr, rd, rd_value, next_pc)
    assert log[3]  == (0x0C, 0x0072C463,  0,  0, 0x14)  # 1st forward blt taken (+8)
    assert log[6]  == (0x1C, 0xFE72C8E3,  0,  0, 0x0C)  # 1st backward blt taken (-16)
    assert log[42] == (0x1C, 0xFE72C8E3,  0,  0, 0x20)  # final backward blt falls through
    assert log[43] == (0x20, 0x00A00513, 10, 10, 0x24)  # addi a0, x0, 10
    assert log[44] == (0x24, 0x00000073,  0,  0, 0x28)  # ecall


def test_x0_write_convention_and_signed_blt():
    program = [
        0x06300013,  # 0x00: addi x0, x0, 99  (write to x0 -> must log rd=0, val=0)
        0xFFF00293,  # 0x04: addi x5, x0, -1  (x5 = 0xFFFFFFFF)
        0x00100313,  # 0x08: addi x6, x0, 1   (x6 = 1)
        0x0062C463,  # 0x0C: blt  x5, x6, +8  (-1 < 1 signed -> taken to 0x14)
        0x00100393,  # 0x10: addi x7, x0, 1   (skipped!)
        0x00000073,  # 0x14: ecall
    ]
    cpu = ISS(program)
    log = cpu.run()

    assert cpu.regs[0] == 0
    assert log[0] == (0x00, 0x06300013, 0, 0, 0x04)
    assert cpu.regs[5] == 0xFFFFFFFF
    assert cpu.regs[7] == 0  # proves signed BLT jumped over 0x10


def test_max_steps_stops_infinite_loop():
    # blt  x5, x0, 0 (infinite self-branch when x5=-1, x6=0)
    program = [
        0xFFF00293,  # addi x5, x0, -1
        0x0002C063,  # blt  x5, x0, 0
    ]
    cpu = ISS(program)
    with pytest.raises(RuntimeError, match="max_steps=10"):
        cpu.run(max_steps=10)