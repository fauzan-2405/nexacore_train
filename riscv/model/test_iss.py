import pytest
from iss import ISS

UNIMPLEMENTED_CASES = [
    (0x407302B3, "0x407302B3"),  # R-type else: sub x5, x6, x7 (opcode 0x33, funct7 0x20)
    (0x00000003, "0x00000003"),  # Top-level opcode else: lb x0, 0(x0) (opcode 0x03)
    (0x00107293, "0x00107293"),  # I-type ALU else: andi x5, x0, 1 (opcode 0x13, funct3 0x7)
    (0x00628463, "0x00628463"),  # Branch else: beq x5, x6, +8 (opcode 0x63, funct3 0x0)
    (0x00100073, "0x00100073"),  # SYSTEM else: ebreak (opcode 0x73, non-ecall)
]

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


@pytest.mark.parametrize("word, expected_hex", UNIMPLEMENTED_CASES)
def test_unimplemented_raises_with_hex_word(word, expected_hex):
    cpu = ISS([word])
    with pytest.raises(NotImplementedError, match=expected_hex):
        cpu.step()


def test_max_steps_stops_infinite_loop():
    # blt x5, x6, 0 (infinite self-branch when x5=-1, x6=0)
    program = [
        0xFFF00293,  # addi x5, x0, -1
        0x0002C063,  # blt  x5, x0, 0
    ]
    cpu = ISS(program)
    with pytest.raises(RuntimeError, match="max_steps=10"):
        cpu.run(max_steps=10)