#!/usr/bin/env python3
"""Audit historical item nutrition; --apply explicitly commits the proposed changes."""
import argparse
import math
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.services import rough

KEYS = ('kcal', 'protein', 'fat', 'carb')


def number(value):
    return '—' if value is None else f'{value:.4f}'.rstrip('0').rstrip('.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='audit without writing (default)')
    mode.add_argument('--apply', action='store_true', help='commit proposed changes')
    parser.add_argument('--db', type=Path, default=Path.home() / 'Documents/DietCalendar/data/dietcal.db')
    args = parser.parse_args()
    db = args.db.resolve()
    conn = sqlite3.connect(db.as_uri() + ('?mode=rw' if args.apply else '?mode=ro'), uri=True)
    conn.row_factory = sqlite3.Row
    counts = {'一致': 0, '需更新': 0, '保留用户覆盖': 0, '无法判定': 0}
    print('id\t名称\t来源类型\t克数\t旧kcal\t新kcal\t差\t旧P\t新P\t旧F\t新F\t旧C\t新C\t处理')
    try:
        # One transaction gives apply an all-or-nothing snapshot.
        conn.execute('BEGIN IMMEDIATE' if args.apply else 'BEGIN')
        rows = conn.execute('SELECT * FROM items ORDER BY id').fetchall()
        for item in rows:
            name = item['name_raw'] or item['name_norm']
            pantry = re.match(r'^__pantry__:(\d+):(.*)$', name)
            display = pantry.group(2) if pantry else name
            food_id, manual, is_rough = item['food_id'], bool(item['manual']), bool(item['rough'])
            source, action, basis, store_basis = '', '', None, False
            if manual and food_id is not None:
                source, action = f'food:{food_id}+manual', '保留用户覆盖'
            elif food_id is not None:
                source = f'food:{food_id}'
                basis = conn.execute('SELECT kcal100, protein100, fat100, carb100 FROM foods WHERE id=?', (food_id,)).fetchone()
                if basis is None: action = '无法判定(食物不存在)'
            elif pantry:
                source = f'pantry:{pantry.group(1)}'
                basis = conn.execute('SELECT kcal100, protein100, fat100, carb100 FROM pantry WHERE id=?', (int(pantry.group(1)),)).fetchone()
                if basis is None: action = '无法判定(储藏库条目不存在)'
            elif name.startswith('__pantry__:'):
                source, action = 'pantry:?', '无法判定(储藏库标记格式错误)'
            elif is_rough and item['rough_match_food_id'] is not None:
                source = f"rough-food:{item['rough_match_food_id']}"
                basis = conn.execute('SELECT kcal100, protein100, fat100, carb100 FROM foods WHERE id=?', (item['rough_match_food_id'],)).fetchone()
                if basis is None: action = '无法判定(粗估匹配食物不存在)'
            elif is_rough:
                source = f"rough:{item['rough_category'] or '按名称分类'}"
                stored = [item['rough_per100_' + k] for k in KEYS]
                if all(v is not None for v in stored):
                    basis = stored
                elif all(v is None for v in stored):
                    basis = list(rough.per100(name, item['method'] or '', item['rough_category']).values())
                    store_basis = True
                else:
                    action = '无法判定(粗估基准不完整)'
            else:
                source, action = 'manual', '保留用户覆盖'
            old = [item[k] for k in KEYS]
            new = None
            if basis is not None:
                if any(v is None or not math.isfinite(v) for v in basis) or item['grams'] is None or not math.isfinite(item['grams']):
                    action = '无法判定(克数或基准无效)'
                else:
                    new = [item['grams'] * v / 100 for v in basis]
                    changed = any(not math.isclose(a, b, rel_tol=0, abs_tol=1e-9) for a, b in zip(old, new))
                    clear_manual = bool(pantry and manual)
                    action = '更新' if changed or clear_manual or store_basis else '跳过(一致)'
                    if clear_manual: action += '(清除manual)'
                    if store_basis: action += '(补存粗估基准)'
                    if args.apply and (changed or clear_manual or store_basis):
                        conn.execute('UPDATE items SET kcal=?, protein=?, fat=?, carb=?, manual=? WHERE id=?', (*new, 0 if clear_manual else item['manual'], item['id']))
                        if store_basis:
                            conn.execute('UPDATE items SET rough_per100_kcal=?, rough_per100_protein=?, rough_per100_fat=?, rough_per100_carb=? WHERE id=?', (*basis, item['id']))
            category = ('无法判定' if action.startswith('无法判定') else '保留用户覆盖' if action == '保留用户覆盖' else '需更新' if action.startswith('更新') else '一致')
            counts[category] += 1
            vals = [str(item['id']), display, source, number(item['grams']), number(old[0]), number(new[0]) if new else '—', (f'{new[0]-old[0]:+.4f}'.rstrip('0').rstrip('.') if new else '—')]
            for n in range(1, 4): vals.extend((number(old[n]), number(new[n]) if new else '—'))
            print('\t'.join(vals + [action]))
        print('汇总：总条数={}，一致={}，需更新={}，保留用户覆盖={}，无法判定={}'.format(len(rows), *counts.values()))
        if args.apply:
            conn.commit()
            print('已提交。')
        else:
            conn.rollback()
            print('预演：未写入数据库。')
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == '__main__':
    main()
