#!/usr/bin/env python3
"""Review or correct linked item nutrients; defaults to a read-only dry run."""
import argparse
import sqlite3
from datetime import datetime
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--db', type=Path, default=Path(__file__).resolve().parents[1] / 'data/dietcal.db')
    args = parser.parse_args()
    path = args.db.resolve()
    if not path.is_file():
        parser.error(f'database does not exist: {path}')
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    backup = path.with_name(f'{path.name}.backup-{datetime.now():%Y%m%d-%H%M%S-%f}')
    with sqlite3.connect(backup) as target:
        conn.backup(target)
    print(f'备份: {backup}')
    rows = conn.execute('''SELECT i.*, f.id AS fid, p.id AS pid,
        CASE WHEN f.id IS NOT NULL THEN f.kcal100 ELSE p.kcal100 END AS b_kcal,
        CASE WHEN f.id IS NOT NULL THEN f.protein100 ELSE p.protein100 END AS b_protein,
        CASE WHEN f.id IS NOT NULL THEN f.fat100 ELSE p.fat100 END AS b_fat,
        CASE WHEN f.id IS NOT NULL THEN f.carb100 ELSE p.carb100 END AS b_carb
        FROM items i JOIN meals m ON m.id=i.meal_id
        LEFT JOIN foods f ON f.id=i.food_id
        LEFT JOIN pantry p ON substr(i.name_raw,1,length('__pantry__:' || p.id || ':'))='__pantry__:' || p.id || ':'
        WHERE m.deleted_at IS NULL''').fetchall()
    keys = ('kcal', 'protein', 'fat', 'carb')
    changes = []
    before = sum(row['kcal'] or 0 for row in rows)
    for row in rows:
        if row['fid'] is None and row['pid'] is None:
            continue
        values = [row['grams'] * (row['b_' + k] or 0) / 100 for k in keys]
        if any(abs((row[k] or 0)-v) > max(abs(v), 1e-9)*0.005 for k, v in zip(keys, values)):
            changes.append((row, values))
    after = before + sum(v[0] - (r['kcal'] or 0) for r, v in changes)
    print(f'{"应用" if args.apply else "dry-run"}: 扫描 {len(rows)} 条，需修正 {len(changes)} 条，总热量 {before:.2f} → {after:.2f} kcal')
    for row, values in changes:
        print(f'  meal={row["meal_id"]} item={row["id"]} kcal {row["kcal"]:.2f} → {values[0]:.2f}')
    conn.close()
    if args.apply:
        conn = sqlite3.connect(path)
        with conn:
            conn.executemany('UPDATE items SET kcal=?, protein=?, fat=?, carb=? WHERE id=?', [(*v, r['id']) for r, v in changes])
            for meal_id in {r['meal_id'] for r, _ in changes}:
                totals = conn.execute('SELECT COALESCE(SUM(kcal),0), COALESCE(SUM(protein),0), MAX(rough) FROM items WHERE meal_id=?', (meal_id,)).fetchone()
                kcal, protein, rough = totals
                conn.execute('UPDATE meals SET est_kcal=?, est_kcal_low=?, est_kcal_high=?, est_protein=? WHERE id=?', (kcal, kcal*(.7 if rough else .85), kcal*(1.35 if rough else 1.15), protein, meal_id))
        conn.close()


if __name__ == '__main__':
    main()
