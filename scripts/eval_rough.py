"""固定种子、按种子库类别等量分层评估粗估；误差为绝对相对误差。"""
import csv
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import rough

# 宽泛的种子类目对应一组可能的粗估类；无法唯一分配的油/调味也显式列出。
CATEGORY_MAP = {
    '蔬菜': {'蔬菜'}, '水果': {'水果'}, '主食/谷物': {'主食', '面食带料', '粥羹'},
    '蛋白类': {'禽肉', '畜肉', '水产', '蛋类', '豆制品'},
    '乳制品/豆奶': {'乳制品', '豆制品', '饮品'},
    '中餐菜品': {'混合菜品', '凉菜', '浓酱汁菜', '汤粥', '粥羹'},
    '西式简餐': {'混合菜品', '面食带料', '浓酱汁菜'},
    '饮品/零食': {'饮品', '甜点', '油炸'}, '油/调味': {'混合菜品'},
}
METHOD = {'蔬菜': '炒', '水果': '生', '主食/谷物': '煮', '蛋白类': '煮',
          '乳制品/豆奶': '生', '中餐菜品': '炒', '西式简餐': '煮',
          '饮品/零食': '生', '油/调味': '生'}

def percentile(values, p):
    values = sorted(values)
    return values[math.ceil(p * len(values)) - 1]

def main():
    groups = defaultdict(list)
    with (Path(__file__).resolve().parents[1] / 'app/seed/foods.csv').open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            groups[row['category']].append(row)
    rng = random.Random(177)
    records = []
    for cat in sorted(groups):
        for row in rng.sample(groups[cat], min(20, len(groups[cat]))):
            result = rough.estimate(row['name'], 100, METHOD[cat])
            kcal, protein = float(row['kcal100']), float(row['protein100'])
            records.append((cat, row, result, abs(result['kcal'] - kcal) / kcal if kcal else None,
                            abs(result['protein'] - protein) / protein if protein else None,
                            result['category'] in CATEGORY_MAP[cat]))
    print('误差为绝对相对误差；真实值为零时该指标不计入。随机种子 177，每类 20 条。')
    print('类别             样本数  kcal中位误差  P90误差  蛋白中位误差  类别命中率')
    for cat in [*sorted(groups), '总体']:
        rs = [r for r in records if cat == '总体' or r[0] == cat]
        ks = [r[3] for r in rs if r[3] is not None]
        ps = [r[4] for r in rs if r[4] is not None]
        print(f'{cat:14} {len(rs):5} {statistics.median(ks):12.1%} {percentile(ks,.9):9.1%} {statistics.median(ps):12.1%} {sum(r[5] for r in rs)/len(rs):10.1%}')
    print('\n能量误差最大 10 条（名称 / 真实 kcal / 粗估 kcal / 粗估类别 / 误差）：')
    for cat, row, result, error, _, _ in sorted((r for r in records if r[3] is not None), key=lambda r:r[3], reverse=True)[:10]:
        print(f"{row['name']} / {row['kcal100']} / {result['kcal']:.0f} / {result['category']} / {error:.1%}")

if __name__ == '__main__':
    main()
