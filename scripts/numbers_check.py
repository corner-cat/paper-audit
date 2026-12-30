#!/usr/bin/env python3
"""Check printed means and binary hit rates. Decisions use exact rational arithmetic."""
import argparse
import json
import math
import re
from decimal import Decimal
from fractions import Fraction as F


def interval(s, tolerance, percent=False):
    if len(s) > 64 or not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", s):
        raise ValueError(f"请用不超过 64 字符的非负十进制数，保留末尾零，去掉单位和百分号。收到 {s!r}")
    x = F(s)
    if percent and x > 100:
        raise ValueError(f"百分数须在 0 到 100 之间。收到 {s!r}")
    step = F(1, 10 ** len(s.partition(".")[2]))
    margin = step / 2 if tolerance == "half" else step
    return max(F(0), x - margin), x, min(F(100), x + margin) if percent else x + margin


def show(x, root=1):
    d = Decimal(x.numerator) / Decimal(x.denominator)
    return format(d if root == 1 else d ** (Decimal(1) / root), ".18g")


def means(args, rows):
    n = len(rows)
    a, _, b = interval(args.target, args.tolerance)
    low, mid, high = zip(*rows)
    sums = list(map(sum, (low, mid, high)))

    def report(lo, center, hi, root=1):
        # For geometric means compare the products to target**n before taking roots.
        result = {"range": [show(lo, root), show(hi, root)],
                  "compatible": lo <= b ** root and hi >= a ** root}
        if center is not None:
            result["center"] = show(center, root)
        return result

    result = {
        "assumptions": "同单位非负数，各格误差可独立变化。加权范围允许任意非负权重且权重和为 1。留一项只检验等权算术平均，位置从 1 起。几何和调和平均只在下界均为正时检验。",
        "target": args.target, "target_interval": [show(a), show(b)],
        "arithmetic": report(*(s / n for s in sums)),
        "weighted_range": report(min(low), None, max(high)),
        "geometric": None, "harmonic": None,
        "single_row_lower_bound": {"index": low.index(max(low)) + 1,
                                   "bound": show(max(low) / n),
                                   "exceeds_target": max(low) > b * n},
        "leave_one_out": [i for i, (l, _, h) in enumerate(rows, 1)
                          if n > 1 and sums[0] - l <= b * (n - 1)
                          and sums[2] - h >= a * (n - 1)],
    }
    if min(low) > 0:
        result["geometric"] = report(*(math.prod(col) for col in (low, mid, high)), root=n)
        result["harmonic"] = report(*(n / sum(1 / x for x in col) for col in (low, mid, high)))
    return result


def counts(args, rows):
    n = args.denominator
    start = n if args.min_denominator is None else args.min_denominator
    if not 1 <= start <= n <= 10**18:
        raise ValueError("分母须满足 1 ≤ 起始分母 ≤ 指定分母 ≤ 10^18")
    if (n - start + 1) * len(rows) > 10_000_000:
        raise ValueError("分母数与数值个数之积超过一千万。请拆分分母范围后分别核查。")

    # 100*k/d in [lo, hi] iff ceil(d*lo/100) <= k <= floor(d*hi/100).
    bounds = [(lo / 100, hi / 100) for lo, _, hi in rows]

    def hits(d, lo, hi):
        return -(-d * lo.numerator // lo.denominator), d * hi.numerator // hi.denominator

    details = []
    for s, (lo, x, hi), bound in zip(args.values, rows, bounds):
        l, h = hits(n, *bound)
        ideal = n * x / 100
        nearest = sorted({math.floor(ideal), math.ceil(ideal)})
        details.append({
            "value": s, "percent_interval": [show(lo), show(hi)],
            "possible_hits": [l, h] if l <= h else None,
            "adjacent": [{"hits": k, "percent": show(F(100 * k, n))} for k in nearest],
            "nearest": [{"hits": k, "percent": show(F(100 * k, n))}
                        for k in nearest if abs(k - ideal) <= F(1, 2)],
        })

    total, examples = 0, []
    prefix_counts = [0] * len(rows)
    for d in range(start, n + 1):
        for i, bound in enumerate(bounds):
            l, h = hits(d, *bound)
            if l > h:
                break
            prefix_counts[i] += 1
        else:
            total += 1
            if len(examples) < 100:
                examples.append(d)
    return {
        "assumptions": "各格是二元命中数除以共同分母的百分数。逐格明细使用指定分母。共同分母只检查各格整数可行性，未检验各格之间的关联约束。",
        "denominator": n, "rows": details,
        "common_denominators": {"searched": [start, n], "count": total,
                                "counts_after_each_row": prefix_counts, "first_100": examples},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    avg = sub.add_parser("mean", help="检验同单位非负数的均值")
    avg.add_argument("--target", required=True)
    rate = sub.add_parser("counts", help="检验 0 到 100 的命中百分数")
    rate.add_argument("--denominator", type=int, required=True)
    rate.add_argument("--min-denominator", type=int, help="含两端枚举共同分母，默认只查指定分母")
    for p in (avg, rate):
        p.add_argument("--tolerance", choices=["half", "full"], default="half",
                       help="每项含目标值允许末位半格（默认）或一整格误差")
        p.add_argument("values", nargs="+", help="非负十进制，保留末尾零，不带单位")
    args = parser.parse_args()
    try:
        rows = [interval(x, args.tolerance, args.mode == "counts") for x in args.values]
        answer = means(args, rows) if args.mode == "mean" else counts(args, rows)
    except ValueError as exc:
        parser.error(str(exc))
    answer.update(values=args.values, tolerance=args.tolerance,
                  note="区间两端均纳入。用精确分数判定，显示值最多 18 位有效数字。通过仅表示在给定条件下未被排除。")
    print(json.dumps(answer, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
