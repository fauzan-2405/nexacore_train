from pathlib import Path
import random

from alu_ref import (
    ALU_ADD,
    ALU_SUB,
    ALU_SLL,
    ALU_SLT,
    ALU_SLTU,
    ALU_XOR,
    ALU_SRL,
    ALU_SRA,
    ALU_OR,
    ALU_AND,
    alu_ref,
)

ALL_VALID_OPS = (
    ALU_ADD,
    ALU_SUB,
    ALU_SLL,
    ALU_SLT,
    ALU_SLTU,
    ALU_XOR,
    ALU_SRL,
    ALU_SRA,
    ALU_OR,
    ALU_AND,
)

UNASSIGNED_OPS = (0x9, 0xA, 0xB, 0xC, 0xE, 0xF)


def build_vectors(num_random: int = 300, seed: int = 2026) -> list[tuple[int, int, int, int]]:
    raw_inputs: list[tuple[int, int, int]] = []

    # 1. Original 20 reference table pairs
    for op in ALL_VALID_OPS:
        raw_inputs.append((op, 0x80000000, 0x00000001))
        raw_inputs.append((op, 0xFFFFFFFF, 0x0000001F))

    # 2. Wrap-around / overflow / underflow boundaries
    raw_inputs.extend([
        (ALU_ADD, 0xFFFFFFFF, 0x00000001),  # unsigned wrap to 0
        (ALU_ADD, 0x7FFFFFFF, 0x00000001),  # signed overflow to 0x80000000
        (ALU_SUB, 0x00000000, 0x00000001),  # unsigned underflow to 0xFFFFFFFF
        (ALU_SUB, 0x80000000, 0x00000001),  # signed underflow to 0x7FFFFFFF
    ])

    # 3. Shift amounts: 0, 1, 31, and upper bits set (0xFFFFFF20 -> shamt = 0)
    shift_vals = (0x80000000, 0x7FFFFFFF, 0xA5A55A5A)
    shift_amts = (0, 1, 31, 0xFFFFFF20)
    for op in (ALU_SLL, ALU_SRL, ALU_SRA):
        for a in shift_vals:
            for b in shift_amts:
                raw_inputs.append((op, a, b))

    # 4. Signed (SLT) vs. unsigned (SLTU) at INT32_MIN / INT32_MAX in both orders
    for op in (ALU_SLT, ALU_SLTU):
        raw_inputs.append((op, 0x80000000, 0x7FFFFFFF))
        raw_inputs.append((op, 0x7FFFFFFF, 0x80000000))
        raw_inputs.append((op, 0x80000000, 0x80000000))
        raw_inputs.append((op, 0x7FFFFFFF, 0x7FFFFFFF))

    # 5. All 6 unassigned alu_op codes with non-zero operands (expected = 0)
    for op in UNASSIGNED_OPS:
        raw_inputs.append((op, 0xFFFFFFFF, 0x12345678))
        raw_inputs.append((op, 0x80000000, 0x00000001))

    # 6. Reproducible random vectors (covering all 16 4-bit opcodes)
    rng = random.Random(seed)
    all_16_ops = ALL_VALID_OPS + UNASSIGNED_OPS
    for _ in range(num_random):
        op = rng.choice(all_16_ops)
        a = rng.getrandbits(32)
        b = rng.getrandbits(32)
        raw_inputs.append((op, a, b))

    return [(op, a, b, alu_ref(op, a, b)) for op, a, b in raw_inputs]


def main() -> None:
    # Resolve ../tb/alu_vectors.mem relative to this script inside riscv/model/
    out_path = Path(__file__).resolve().parent.parent / "tb" / "alu_vectors.mem"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    vectors = build_vectors(num_random=300, seed=2026)

    with out_path.open("w", encoding="utf-8", newline="\n") as f:
        for alu_op, a, b, expected in vectors:
            f.write(f"{alu_op:08X} {a:08X} {b:08X} {expected:08X}\n")

    print(f"Wrote {len(vectors)} ALU test vectors ({len(vectors) * 4} words) to {out_path}")


if __name__ == "__main__":
    main()