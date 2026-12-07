"""Generate test vectors for the RISC-V branch comparator.

Output format (whitespace-separated 32-bit hex words, one vector per line):
    <branch_en> <funct3> <a> <b> <expected>
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Iterable, Iterator, List, Sequence, Tuple

from branch_ref import branch_ref

MASK32 = 0xFFFFFFFF
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "tb" / "branch_vectors.mem"

ALL_FUNCT3: Tuple[int, ...] = (0b000, 0b001, 0b010, 0b011, 0b100, 0b101, 0b110, 0b111)

CORNER_PAIRS: Tuple[Tuple[int, int], ...] = (
    # Equal operands (zero, positive, negative, max unsigned)
    (0x00000000, 0x00000000),
    (0x00000001, 0x00000001),
    (0x80000000, 0x80000000),
    (0x7FFFFFFF, 0x7FFFFFFF),
    (0xFFFFFFFF, 0xFFFFFFFF),
    # 0xFFFFFFFF (-1 signed / 2**32 - 1 unsigned) vs 1 in both orders
    (0xFFFFFFFF, 0x00000001),
    (0x00000001, 0xFFFFFFFF),
    # 0x80000000 (INT32_MIN) vs 0x7FFFFFFF (INT32_MAX) in both orders
    (0x80000000, 0x7FFFFFFF),
    (0x7FFFFFFF, 0x80000000),
)


def _emit_pair(
    branch_en: int,
    a: int,
    b: int,
    funct3_values: Sequence[int],
) -> Iterator[str]:
    en_u1 = branch_en & 0x1
    a_u32 = a & MASK32
    b_u32 = b & MASK32
    for fn in funct3_values:
        fn_u3 = fn & 0x7
        exp = int(branch_ref(fn_u3, a_u32, b_u32, branch_en=en_u1)) & MASK32
        yield f"{en_u1:08X} {fn_u3:08X} {a_u32:08X} {b_u32:08X} {exp:08X}"


def iter_vectors(
    num_near_equal: int = 16,
    num_random: int = 128,
    num_disabled_random: int = 7,
    seed: int = 20261207,
    funct3_values: Sequence[int] = ALL_FUNCT3,
    corner_pairs: Sequence[Tuple[int, int]] = CORNER_PAIRS,
) -> Iterator[str]:
    """Yield formatted lines: `<branch_en> <funct3> <a> <b> <expected>` in hex."""
    # 1. Directed corner pairs with branch_en = 1 (9 * 8 = 72 vectors)
    for a, b in corner_pairs:
        yield from _emit_pair(1, a, b, funct3_values)

    rng = random.Random(seed)

    # 2. Near-equal pairs with branch_en = 1 (16 * 3 * 8 = 384 vectors)
    for _ in range(num_near_equal):
        a = rng.randrange(0, 0x100000000)
        yield from _emit_pair(1, a, a, funct3_values)
        yield from _emit_pair(1, a, (a + 1) & MASK32, funct3_values)
        yield from _emit_pair(1, a, (a - 1) & MASK32, funct3_values)

    # 3. Uniform random pairs with branch_en = 1 (128 * 8 = 1024 vectors)
    for _ in range(num_random):
        a = rng.randrange(0, 0x100000000)
        b = rng.randrange(0, 0x100000000)
        yield from _emit_pair(1, a, b, funct3_values)

    # 4. Disabled branch_en = 0 cases: corners + random pairs ((9 + 7) * 8 = 128 vectors, all expected = 0)
    for a, b in corner_pairs:
        yield from _emit_pair(0, a, b, funct3_values)
    for _ in range(num_disabled_random):
        a = rng.randrange(0, 0x100000000)
        b = rng.randrange(0, 0x100000000)
        yield from _emit_pair(0, a, b, funct3_values)


def generate_vectors(
    num_near_equal: int = 16,
    num_random: int = 128,
    num_disabled_random: int = 7,
    seed: int = 20261207,
) -> List[str]:
    """Return all vector lines as a list of strings."""
    return list(
        iter_vectors(
            num_near_equal=num_near_equal,
            num_random=num_random,
            num_disabled_random=num_disabled_random,
            seed=seed,
        )
    )


def write_vectors(
    output_path: Path,
    num_near_equal: int = 16,
    num_random: int = 128,
    num_disabled_random: int = 7,
    seed: int = 20261207,
) -> int:
    """Write vectors to `output_path` and return the number of lines written."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines: Iterable[str] = iter_vectors(
        num_near_equal=num_near_equal,
        num_random=num_random,
        num_disabled_random=num_disabled_random,
        seed=seed,
    )
    count = 0
    with output_path.open("w", encoding="utf-8", newline="\n") as fh:
        for line in lines:
            fh.write(f"{line}\n")
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate branch comparator test vectors.")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--num-near-equal", type=int, default=16)
    parser.add_argument("-n", "--num-random", type=int, default=128)
    parser.add_argument("--num-disabled-random", type=int, default=7)
    parser.add_argument("--seed", type=int, default=20261207)
    args = parser.parse_args()

    total = write_vectors(
        args.output,
        num_near_equal=args.num_near_equal,
        num_random=args.num_random,
        num_disabled_random=args.num_disabled_random,
        seed=args.seed,
    )
    print(f"Wrote {total} branch test vectors ({total * 5} words) to {args.output} (seed={args.seed})")


if __name__ == "__main__":
    main()