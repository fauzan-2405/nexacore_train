"""Generate stateful load/store test vectors for store_align + dmem_rv32i + load_extend.

Output format (5 whitespace-separated 32-bit hex words per line):
    <we> <funct3> <addr> <rs2> <expected_rdata>
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from riscv_decode import sign_extend

MASK32 = 0xFFFFFFFF
ADDR_BITS = 10
MEM_BYTES = (1 << ADDR_BITS) * 4  # 4096 bytes (0x0000..0x0FFF)
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "tb" / "dmem_vectors.mem"


class DmemRef:
    def __init__(self, mem_bytes: int = MEM_BYTES) -> None:
        self.mem_bytes = mem_bytes
        self.dmem: dict[int, int] = {}

    def store(self, funct3: int, addr: int, rs2: int) -> None:
        addr &= MASK32
        rs2 &= MASK32
        if addr >= self.mem_bytes:
            return
        fn = funct3 & 0x7
        if fn == 0x0:  # SB
            self.dmem[addr] = rs2 & 0xFF
        elif fn == 0x1 and not (addr & 0x1):  # Aligned SH (addr[1:0] in {00, 10})
            self.dmem[addr] = rs2 & 0xFF
            self.dmem[addr + 1] = (rs2 >> 8) & 0xFF
        elif fn == 0x2 and not (addr & 0x3):  # Aligned SW (addr[1:0] == 00)
            for i in range(4):
                self.dmem[addr + i] = (rs2 >> (8 * i)) & 0xFF

    def load(self, funct3: int, addr: int) -> int:
        addr &= MASK32
        off = addr & 0x3
        fn = funct3 & 0x7
        size = fn & 0x3
        is_unsigned = (fn >> 2) & 0x1

        # Misaligned halfword (offsets 1, 3) or misaligned word (offsets 1, 2, 3) -> 0
        if (size == 0x1 and (off & 0x1)) or (size == 0x2 and off != 0):
            return 0

        word_base = addr & ~0x3
        if word_base >= self.mem_bytes:
            word = 0
        else:
            word = sum((self.dmem.get(word_base + i, 0) & 0xFF) << (8 * i) for i in range(4))

        if size == 0x0:
            b = (word >> (8 * off)) & 0xFF
            return b if is_unsigned else (sign_extend(b, 8) & MASK32)
        if size == 0x1:
            h = (word >> (16 if (off & 0x2) else 0)) & 0xFFFF
            return h if is_unsigned else (sign_extend(h, 16) & MASK32)
        if size == 0x2:
            return 0 if is_unsigned else (word & MASK32)
        return 0


def write_vectors(output_path: Path, seed: int = 20261210) -> int:
    ref = DmemRef()
    lines: list[str] = []

    def emit_store(fn: int, addr: int, rs2: int) -> None:
        ref.store(fn, addr, rs2)
        lines.append(f"{1:08X} {fn & 7:08X} {addr & MASK32:08X} {rs2 & MASK32:08X} {0:08X}")

    def emit_load(fn: int, addr: int) -> None:
        exp = ref.load(fn, addr)
        # Put non-zero poison data on rs2 during loads to verify we=0 blocks writes
        poison = 0xDEAD0000 | (fn & 7)
        lines.append(f"{0:08X} {fn & 7:08X} {addr & MASK32:08X} {poison:08X} {exp:08X}")

    # 1. Unwritten memory reads return 0 (5 vectors)
    for fn in (0, 1, 2, 4, 5):
        emit_load(fn, 0x0000)

    # 2. 12-row load extension table on 0x80FF7F01 + LW check (14 vectors)
    emit_store(0x2, 0x0000, 0x80FF7F01)
    for off in range(4):
        emit_load(0x0, off)
        emit_load(0x4, off)
    for off in (0, 2):
        emit_load(0x1, off)
        emit_load(0x5, off)
    emit_load(0x2, 0x0000)

    # 3. Partial SB / SH lane overwrites (10 vectors)
    emit_store(0x2, 0x0100, 0xFFFFFFFF)
    emit_store(0x1, 0x0102, 0xABCD1234)
    emit_load(0x2, 0x0100)
    emit_store(0x0, 0x0101, 0x9988777A)
    emit_load(0x2, 0x0100)
    emit_store(0x0, 0x0100, 0x11223344)
    emit_store(0x0, 0x0103, 0x55667788)
    emit_load(0x2, 0x0100)
    emit_store(0x1, 0x0100, 0xCAFEBEEF)
    emit_load(0x2, 0x0100)

    # 4. Misaligned SH/SW stores, invalid funct3 stores, AND misaligned LH/LHU/LW loads (19 vectors)
    emit_store(0x2, 0x0200, 0xCAFEBABE)
    for bad_off in (1, 3):
        emit_store(0x1, 0x0200 + bad_off, 0x00000000)  # Misaligned SH store (2)
    for bad_off in (1, 2, 3):
        emit_store(0x2, 0x0200 + bad_off, 0x00000000)  # Misaligned SW store (3)
    for bad_fn in (3, 4, 5, 6, 7):
        emit_store(bad_fn, 0x0200, 0x00000000)         # Invalid funct3 store (5)
    emit_load(0x2, 0x0200)                             # Aligned LW -> still 0xCAFEBABE (1)
    for bad_off in (1, 3):
        emit_load(0x1, 0x0200 + bad_off)               # Misaligned LH -> 0 (2)
        emit_load(0x5, 0x0200 + bad_off)               # Misaligned LHU -> 0 (2)
    for bad_off in (1, 2, 3):
        emit_load(0x2, 0x0200 + bad_off)               # Misaligned LW -> 0 (3)

    # 5. Out-of-range anti-aliasing & zero-read checks (9 vectors)
    emit_store(0x2, 0x0000, 0x11223344)
    emit_store(0x2, 0x0FEC, 0x55667788)
    emit_store(0x2, 0x1000, 0xDEADBEEF)      # First OOR word (would alias 0x0000)
    emit_store(0x2, 0xFFFFFFEC, 0x00000035)  # Uninitialized stack OOR (would alias 0x0FEC)
    emit_load(0x2, 0x0000)
    emit_load(0x2, 0x0FEC)
    emit_load(0x2, 0x1000)
    emit_load(0x0, 0xFFFFFFEC)
    emit_load(0x1, 0xFFFFFFEE)

    # 6. Randomized in-range aligned loads & stores (200 vectors -> 257 total)
    rng = random.Random(seed)
    for _ in range(200):
        if rng.random() < 0.45:
            fn = rng.choice((0x0, 0x1, 0x2))
            step = 1 if fn == 0x0 else (2 if fn == 0x1 else 4)
            emit_store(fn, rng.randrange(0, MEM_BYTES, step), rng.getrandbits(32))
        else:
            fn = rng.choice((0x0, 0x1, 0x2, 0x4, 0x5))
            step = 1 if fn in (0x0, 0x4) else (2 if fn in (0x1, 0x5) else 4)
            emit_load(fn, rng.randrange(0, MEM_BYTES, step))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate data memory test vectors.")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=20261210)
    args = parser.parse_args()

    total = write_vectors(args.output, seed=args.seed)
    print(f"Wrote {total} dmem test vectors ({total * 5} words) to {args.output}")


if __name__ == "__main__":
    main()