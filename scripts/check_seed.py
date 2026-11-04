"""检查食物种子的结构和营养数据。"""
import csv
import sys
from collections import Counter
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "app/seed/foods.csv"
FIELDS = ("name", "alias", "category", "kcal100", "protein100", "fat100",
          "carb100", "fiber100", "default_g", "source")
ALCOHOL = {"啤酒", "红葡萄酒", "白葡萄酒", "白酒"}


def main():
    with PATH.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        header = reader.fieldnames
        rows = list(reader)
    counts = Counter(row.get("category", "") for row in rows)
    names = Counter(row.get("name", "") for row in rows)
    duplicates = {name: count for name, count in names.items() if count > 1}
    # alias is explicitly allowed to be empty.
    empty = [(i, field) for i, row in enumerate(rows, 2)
             for field in FIELDS if field not in ("alias", "fiber100") and not (row.get(field) or "").strip()]
    bad_rows = [i for i, row in enumerate(rows, 2) if None in row or any(row.get(k) is None for k in FIELDS)]
    deviations, invalid, out_of_range, ratios = [], [], [], []
    for i, row in enumerate(rows, 2):
        try:
            kcal, protein, fat, carb, portion = (float(row[k]) for k in
                ("kcal100", "protein100", "fat100", "carb100", "default_g"))
            fiber = float(row["fiber100"]) if row["fiber100"].strip() else 0
            import math
            if not all(math.isfinite(x) and x >= 0 for x in (kcal, protein, fat, carb, fiber)) or not math.isfinite(portion) or portion <= 0:
                raise ValueError
            if kcal > 900 or any(x > 100 for x in (protein, fat, carb, fiber)) or protein + fat + carb > 100.5:
                out_of_range.append(row["name"])
            if row.get("name") not in ALCOHOL and fiber < 5 and kcal > 0:
                ratios.append((abs(4 * protein + 9 * fat + 4 * carb - kcal) / kcal, row["name"]))
            if row.get("name") not in ALCOHOL and fiber < 5 and abs(4 * protein + 9 * fat + 4 * carb - kcal) > 0.12 * kcal + 1e-9:
                deviations.append(row.get("name", f"第{i}行"))
        except (ValueError, TypeError, KeyError):
            invalid.append(i)
    zero_alias = sum(row.get("alias") == "0" for row in rows)
    print(f"总条数: {len(rows)}")
    print("来源分布: " + "、".join(f"{key} {value}" for key, value in sorted(Counter(row['source'] for row in rows).items())))
    print("分类条数: " + "、".join(f"{key} {value}" for key, value in sorted(counts.items())))
    print(f"重复名: {len(duplicates)} {duplicates}")
    print(f"空单元格（允许空 alias 和 fiber100）: {len(empty)} {empty}")
    print(f"4/9/4 偏差超限项: {len(deviations)} {deviations}")
    maximum, maximum_name = max(ratios, default=(0, '无'))
    print(f"4/9/4 最大相对偏差（不含酒类及纤维≥5）: {maximum:.2%} {maximum_name}")
    print(f"数值越界条数（能量≤900，营养素各≤100且三大营养素总和≤100.5 g）: {len(out_of_range)} {out_of_range}")
    print(f"alias 为 0: {zero_alias}")
    print(f"格式或数值无效: {len(bad_rows) + len(invalid)}")
    return int(header != list(FIELDS) or len(rows) != 1223 or bool(duplicates or empty or deviations or out_of_range or zero_alias or bad_rows or invalid))


if __name__ == "__main__":
    sys.exit(main())
