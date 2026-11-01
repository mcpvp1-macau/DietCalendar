#!/usr/bin/env python3
"""Preview or purge historical soft deletions and unreferenced photo files.

Stop writers before --apply: the database commit precedes filesystem deletion.
DATA_DIR defaults to ~/Documents/DietCalendar/data (outside the repo).
"""
import argparse
import os
import sqlite3
import sys
from pathlib import Path

DATA_DIR = Path(os.environ.get('DATA_DIR', Path.home() / 'Documents/DietCalendar/data'))


def family(key):
    path = Path(key)
    if path.is_absolute() or '..' in path.parts or not path.name:
        raise ValueError(f'unsafe active photo key: {key!r}')
    name = path.stem
    for suffix in ('_orig', '_vlm', '_t'):
        if name.endswith(suffix):
            name = name[:-len(suffix)]
            break
    return (path.parent / name).as_posix()


def safe_file(root, path):
    rel = path.relative_to(root)
    if '..' in rel.parts:
        raise ValueError(f'unsafe path: {path}')
    current = root
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            print(f'WARNING: skipping symlink: {current}', file=sys.stderr)
            return False
    resolved = path.resolve()
    if resolved == root or not resolved.is_relative_to(root):
        raise ValueError(f'path outside photos: {path}')
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--apply', action='store_true')
    group.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    photos = DATA_DIR / 'photos'
    if photos.is_symlink():
        raise ValueError(f'photos root is a symlink: {photos}')
    root = photos.resolve()
    database = DATA_DIR / 'dietcal.db'
    if not database.is_file():
        raise FileNotFoundError(database)
    conn = sqlite3.connect(f'{database.resolve().as_uri()}?mode=rw', uri=True, timeout=30)
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        conn.execute('BEGIN IMMEDIATE' if args.apply else 'BEGIN')
        deleted_meals = 'SELECT id FROM meals WHERE deleted_at IS NOT NULL'
        deleted_photos = f'SELECT id FROM meal_photos WHERE deleted_at IS NOT NULL OR meal_id IN ({deleted_meals})'
        counts = {
            'items': conn.execute(f'SELECT count(*) FROM items WHERE meal_id IN ({deleted_meals}) OR source_photo_id IN ({deleted_photos})').fetchone()[0],
            'meal_photos': conn.execute(f'SELECT count(*) FROM meal_photos WHERE id IN ({deleted_photos})').fetchone()[0],
            'meals': conn.execute(f'SELECT count(*) FROM meals WHERE id IN ({deleted_meals})').fetchone()[0],
        }
        keys = conn.execute('SELECT photo_key,thumb_key FROM meals WHERE deleted_at IS NULL').fetchall()
        keys += conn.execute('SELECT p.photo_key,p.thumb_key FROM meal_photos p JOIN meals m ON m.id=p.meal_id WHERE m.deleted_at IS NULL AND p.deleted_at IS NULL').fetchall()
        keys += conn.execute('SELECT photo_key FROM pantry WHERE photo_key IS NOT NULL').fetchall()
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pantry_photos'").fetchone():
            keys += conn.execute('SELECT photo_key FROM pantry_photos').fetchall()
        active = {family(k) for row in keys for k in row if k}
        candidates = []
        if root.exists():
            for directory, dirs, files in os.walk(root, followlinks=False):
                base = Path(directory)
                for name in list(dirs):
                    if (base / name).is_symlink():
                        print(f'WARNING: skipping symlink: {base / name}', file=sys.stderr)
                        dirs.remove(name)
                for name in files:
                    path = base / name
                    if not safe_file(root, path):
                        continue
                    if family(path.relative_to(root).as_posix()) not in active:
                        candidates.append((path, path.stat().st_size))
        candidates.sort()
        print(('APPLY' if args.apply else 'DRY-RUN') + ': DB ' + ', '.join(f'{k}={v}' for k, v in counts.items()))
        print(f'Files: {len(candidates)}, bytes: {sum(size for _, size in candidates)}')
        for path, _ in candidates[:10]:
            print(f'  {path}')
        if not any(counts.values()) and not candidates:
            print('无需清理')
        if not args.apply:
            conn.rollback()
            return
        # A legacy soft-deleted photo may still be the meal's representative.
        conn.execute(f'''UPDATE meals SET photo_key=(SELECT photo_key FROM meal_photos p WHERE p.meal_id=meals.id AND p.deleted_at IS NULL ORDER BY position LIMIT 1), thumb_key=(SELECT thumb_key FROM meal_photos p WHERE p.meal_id=meals.id AND p.deleted_at IS NULL ORDER BY position LIMIT 1) WHERE deleted_at IS NULL AND EXISTS (SELECT 1 FROM meal_photos p WHERE p.meal_id=meals.id AND p.deleted_at IS NOT NULL AND (p.photo_key=meals.photo_key OR p.thumb_key=meals.thumb_key))''')
        conn.execute(f'DELETE FROM items WHERE meal_id IN ({deleted_meals}) OR source_photo_id IN ({deleted_photos})')
        conn.execute(f'DELETE FROM meal_photos WHERE id IN ({deleted_photos})')
        conn.execute(f'DELETE FROM meals WHERE id IN ({deleted_meals})')
        conn.commit()
    finally:
        conn.close()
    removed = size_removed = failed = 0
    for path, size in candidates:
        try:
            if not safe_file(root, path):
                failed += 1
                continue
            path.unlink()
            removed += 1
            size_removed += size
        except OSError as exc:
            failed += 1
            print(f'WARNING: failed to delete {path}: {exc}', file=sys.stderr)
    print(f'Final: DB ' + ', '.join(f'{k}={v}' for k, v in counts.items()) + f'; files={removed}, bytes={size_removed}, failed={failed}')
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main()
