import pytest
from iss import ISS


def test_loop_sum_and_retire_log():
    # Sums 1 + 2 + 3 into x6 using x5 as counter and x7 as limit (4):
    # 0x00: addi x5, x0, 1      -> 0x00100293
    # 0x04: addi x6, x0, 0      -> 0x00000313
    # 0x08: addi x7, x0, 4      -> 0x00400393
    # loop (0x0C):
    # 0x0C: add  x6, x6, x5     -> 0x00530333
    # 0x10: addi x5, x5, 1      -> 0x00128293
    # 0x14: blt  x5, x7, -8     -> 0xFE72CCE3 (jumps back to 0x0C)
    # 0x18: ecall               -> 0x00000073
    program = [
        0x00100293,
        0x00000313,
        0x00400393,
        0x00530333,
        0x00128293,
        0xFE72CCE3,
        0x00000073,
    ]
    cpu = ISS(program)
    log = cpu.run()

    assert cpu.halted is True
    assert cpu.regs[6] == 6   # 1 + 2 + 3
    assert cpu.regs[5] == 4
    assert len(log) == 13     # 3 init + 3 iterations * 3 instrs + 1 ecall

    # Check branch taken vs not-taken retire convention (rd=0, rd_value=0)
    assert log[5] == (0x14, 0xFE72CCE3, 0, 0, 0x0C)   # 1st blt taken
    assert log[11] == (0x14, 0xFE72CCE3, 0, 0, 0x18)  # 3rd blt falls through
    assert log[12] == (0x18, 0x00000073, 0, 0, 0x1C)  # ecall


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


def test_unimplemented_raises_with_hex_word():
    # sub x5, x6, x7 (0x407302B3) has funct7=0x20, not implemented yet
    cpu = ISS([0x407302B3])
    with pytest.raises(NotImplementedError, match="0x407302B3"):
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