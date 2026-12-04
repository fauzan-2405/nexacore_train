from pathlib import Path
import random

from riscv_decode import imm_i, imm_s, imm_b, imm_u, imm_j
from test_decode import (
    IMM_I_CASES,
    IMM_S_CASES,
    IMM_B_CASES,
    IMM_U_CASES,
    IMM_J_CASES,
)

MASK32 = 0xFFFFFFFF

# Immediate format selectors:
# 0: I-type, 1: S-type, 2: B-type, 3: U-type, 4: J-type
IMM_FORMATS = [
    (0, "I", imm_i, IMM_I_CASES),
    (1, "S", imm_s, IMM_S_CASES),
    (2, "B", imm_b, IMM_B_CASES),
    (3, "U", imm_u, IMM_U_CASES),
    (4, "J", imm_j, IMM_J_CASES),
]


def build_vectors(random_per_type: int = 60, seed: int = 2026) -> list[tuple[int, int, int]]:
    rng = random.Random(seed)
    vectors: list[tuple[int, int, int]] = []

    for imm_sel, _name, imm_fn, directed_cases in IMM_FORMATS:
        # 1. Reuse every directed word from test_decode.py
        for word, expected_signed in directed_cases:
            expected = imm_fn(word) & MASK32
            assert expected == (expected_signed & MASK32)
            vectors.append((imm_sel, word & MASK32, expected))

        # 2. Add random 32-bit instruction words for this immediate format
        for _ in range(random_per_type):
            word = rng.getrandbits(32)
            expected = imm_fn(word) & MASK32
            vectors.append((imm_sel, word, expected))

    return vectors


def main() -> None:
    out_path = Path(__file__).resolve().parent.parent / "tb" / "imm_vectors.mem"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    vectors = build_vectors(random_per_type=60, seed=2026)

    with out_path.open("w", encoding="utf-8", newline="\n") as f:
        for imm_sel, instr, expected in vectors:
            f.write(f"{imm_sel:08X} {instr:08X} {expected:08X}\n")

    print(f"Wrote {len(vectors)} immediate test vectors ({len(vectors) * 3} words) to {out_path}")


if __name__ == "__main__":
    main()