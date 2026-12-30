#!/usr/bin/env python3
"""Compare printed before/after matrices, with and without rounding the differences."""
import argparse
import csv
import json
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext
from itertools import combinations, islice
from pathlib import Path


def read_groups(path):
    if not path.is_file() or path.stat().st_size > 8 * 1024**2:
        raise ValueError("请提供不超过 8 MiB 的 CSV 文件")
    groups = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        if next(reader, None) != ["group", "row", "column", "before", "after"]:
            raise ValueError("需要表头 group,row,column,before,after")
        for n, fields in enumerate(reader, 1):
            if n > 20_000:
                raise ValueError("超过 20000 格，请按完整的组分开核查")
            if len(fields) != 5 or not all(x.strip() for x in fields):
                raise ValueError(f"第 {reader.line_num} 行需要五个非空字段")
            group, row, col, a, b = (x.strip() for x in fields)
            if max(map(len, (group, row, col))) > 120:
                raise ValueError(f"第 {reader.line_num} 行的组名或行列名超过 120 字符")
            for x in (a, b):
                if len(x) > 64 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", x):
                    raise ValueError(f"第 {reader.line_num} 行需要不带单位的十进制印刷数，最多 64 字符")
            cells = groups.setdefault(group, {})
            if (row, col) in cells:
                raise ValueError(f"第 {reader.line_num} 行重复格 {(group, row, col)!r}")
            cells[row, col] = (Decimal(a), Decimal(b))
    if not groups:
        raise ValueError("未提供数据格")
    return groups


def show(x):
    return format(x.copy_abs() if x.is_zero() else x, "f")


def matrix(data):
    return [[show(x) for x in row] for row in data]


def scan(labels, vectors):
    if len(vectors[0]) < 2:
        return None
    # Two vectors share a signature exactly when they differ by one constant.
    signatures, constant, pairs = {}, {}, []
    for name, vector in zip(labels, vectors):
        signature = tuple(x - vector[0] for x in vector)
        if not any(signature):
            constant[name] = show(vector[0])
        signatures.setdefault(signature, []).append((name, vector[0]))
    for bucket in signatures.values():
        for (a, x), (b, y) in combinations(bucket, 2):
            pairs.append([a, b, show(y - x)])
    return {"constant": constant, "pairs_tested": len(labels) * (len(labels) - 1) // 2,
            "pairs": pairs}


def analyze(rows, cols, d):
    result = {"changes": matrix(d), "rows": scan(rows, d),
              "columns": scan(cols, list(zip(*d))), "additive": None}
    if len(rows) > 1 and len(cols) > 1:
        residuals = [[x - row[0] - top + d[0][0] for x, top in zip(row[1:], d[0][1:])]
                     for row in d[1:]]
        result["additive"] = {
            "fitted_cells": len(rows) + len(cols) - 1,
            "predicted_cells": (len(rows) - 1) * (len(cols) - 1),
            "exact_matches": sum(x == 0 for row in residuals for x in row),
            "residuals": matrix(residuals),
        }
    return result


def audit(groups, places):
    result, pair_count = [], 0
    unit = Decimal(1).scaleb(-places)
    for name, cells in groups.items():
        rows = list(dict.fromkeys(r for r, _ in cells))
        cols = list(dict.fromkeys(c for _, c in cells))
        missing = len(rows) * len(cols) - len(cells)
        if missing:
            absent = ((r, c) for r in rows for c in cols if (r, c) not in cells)
            raise ValueError(f"组 {name!r} 缺 {missing} 格，前几项为 {list(islice(absent, 5))}")
        if min(len(rows), len(cols)) > 1:
            pair_count += sum(k * (k - 1) // 2 for k in (len(rows), len(cols)))
            if pair_count > 30_000:
                raise ValueError("整批行列对超过 30000 对，未输出部分结果。请按完整组拆分，单组超限需另行计算。")
        before = [[cells[r, c][0] for c in cols] for r in rows]
        after = [[cells[r, c][1] for c in cols] for r in rows]
        raw = [[b - a for a, b in zip(first, last)] for first, last in zip(before, after)]
        rounded = [[x.quantize(unit, rounding=ROUND_HALF_UP) for x in row] for row in raw]
        result.append({"group": name, "rows": rows, "columns": cols,
                       "before": matrix(before), "after": matrix(after),
                       "printed": analyze(rows, cols, raw), "rounded": analyze(rows, cols, rounded)})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="UTF-8，表头 group,row,column,before,after")
    parser.add_argument("--places", type=int, default=1, help="相减后保留的小数位数，默认 1")
    args = parser.parse_args()
    if not 0 <= args.places <= 64:
        parser.error("--places 取值为 0 到 64")
    try:
        with localcontext() as ctx:
            ctx.prec = 136  # 64 integer places, 64 fractional places and carry digits.
            groups = audit(read_groups(args.csv), args.places)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "places": args.places,
        "method": "输入为印刷数。printed 取 after − before，rounded 再按 ROUND_HALF_UP 舍入。矩阵按各组行、列首次出现顺序排列。",
        "pairs": "每项依次为甲、乙、乙减甲的恒定差。constant 列出向量内恒定值。向量长度不足 2 时该方向为 null。",
        "additive": "首行首列拟合。非锚格预测为同行首格加同列首格减左上角。残差为实际变化减预测，按原序去除首行首列。非锚格未参与拟合，可能彼此相关。单行或单列时为 null。",
        "groups": groups,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
