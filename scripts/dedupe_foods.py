#!/usr/bin/env python3
"""T220: transactional historical migration; seed output is staged, never installed here."""
import argparse
import csv
import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'scripts/dedupe_foods_plan.json'
SEED = ROOT / 'app/seed/foods.csv'
KEYS = ('kcal', 'protein', 'fat', 'carb')
CORRECTIONS = {'带鱼（生）': (238, 16.5, 20.9, 0, 'MEXT'),
               '鲫鱼（生）': (93, 18.2, 2.5, 0.1, 'MEXT')}

def build_plan():
    groups = json.loads(PLAN.read_text())
    result = []
    for name, rows in groups.items():
        old = next(x for x in rows if x['name'] == name)
        targetname = {'米饭':'米饭（熟）', '毛豆':'毛豆（鲜）', '无花果':'无花果（生）', '苋菜':'苋菜（生）'}.get(name, name+'（生）')
        target = next((x.copy() for x in rows if x['name'] == targetname), None)
        rename = target is None
        if rename:
            target = old.copy(); target['name'] = targetname
        if targetname in CORRECTIONS:
            for k, v in zip(('kcal100','protein100','fat100','carb100','source'), CORRECTIONS[targetname]): target[k] = str(v)
        result.append((old, target, rename))
    return result

def stage_seed(plan, path):
    with SEED.open(encoding='utf-8', newline='') as f:
        reader=csv.DictReader(f); fields=reader.fieldnames; rows=list(reader)
    byname={x['name']:x for x in rows}
    if len(rows) == 1260 and all(old['name'] not in byname and target['name'] in byname for old,target,_ in plan):
        print('种子已经完成迁移。')
        return True
    if len(rows)!=1312 or not all(old['name'] in byname for old,_,_ in plan):
        raise ValueError('seed 不处于预期的迁移前或迁移后状态')
    removed=set()
    for old, target, rename in plan:
        if rename:
            byname[old['name']]['name']=target['name']
            existing=byname[old['name']]
        else:
            existing=byname[target['name']]; removed.add(old['name'])
            existing.update({k:target[k] for k in ('kcal100','protein100','fat100','carb100','source')})
        aliases=list(filter(None,existing['alias'].split('|')))
        for alias in [old['name'], *old['alias'].split('|')]:
            if alias and alias!=existing['name'] and alias not in aliases: aliases.append(alias)
        existing['alias']='|'.join(aliases)
    rows=[x for x in rows if x['name'] not in removed]
    owners={}
    for row in rows:
        for term in set([row['name'], *filter(None,row['alias'].split('|'))]):
            if term in owners: raise ValueError(f'别名冲突 {term}: {owners[term]} / {row["name"]}')
            owners[term]=row['name']
    if path:
        if path.resolve() == SEED.resolve(): raise ValueError('不能直接覆盖运行种子，必须在数据库提交后另行安装')
        with path.open('w',encoding='utf-8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=fields,lineterminator='\n'); writer.writeheader(); writer.writerows(rows)
    print(f'待安装种子: {path or "未写文件"}，{len(rows)} 行，删除 {len(removed)} 行')
    return False


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(); mode.add_argument('--dry-run',action='store_true'); mode.add_argument('--apply',action='store_true')
    p.add_argument('--db',type=Path,default=Path(os.environ.get('DATA_DIR',str(Path.home()/'Documents/DietCalendar/data')))/'dietcal.db')
    p.add_argument('--seed-output',type=Path,help='准备新种子的路径；确认 DB 应用成功后另行安装')
    args=p.parse_args(); plan=build_plan(); already=stage_seed(plan,args.seed_output)
    conn=sqlite3.connect(args.db.resolve().as_uri()+'?mode=rw',uri=True)
    conn.row_factory=sqlite3.Row; conn.execute('PRAGMA foreign_keys=ON')
    try:
        conn.execute('BEGIN IMMEDIATE' if args.apply else 'BEGIN')
        if already:
            for old,target,_ in plan:
                if conn.execute('SELECT 1 FROM foods WHERE name=?',(old['name'],)).fetchone() or not conn.execute('SELECT 1 FROM foods WHERE name=? AND retired=0',(target['name'],)).fetchone():
                    raise ValueError('种子与数据库迁移状态不一致')
                row=conn.execute('SELECT kcal100,protein100,fat100,carb100,source FROM foods WHERE name=?',(target['name'],)).fetchone()
                if target['name'] in CORRECTIONS and tuple(row)!=CORRECTIONS[target['name']]: raise ValueError('修正值不一致')
            if conn.execute('PRAGMA foreign_key_check').fetchall(): raise ValueError('外键异常')
            conn.rollback(); print('数据库已经完成迁移，无需重复执行；未写入数据库。'); return
        snapshot=conn.execute('SELECT (SELECT count(*) FROM foods WHERE retired=0), (SELECT count(*) FROM items), count(*), coalesce(sum(est_kcal),0) FROM meals').fetchone()
        print('迁移前 foods活动/items/meals/SUM(est_kcal):',*snapshot)
        updates=[]; affected=set(); ids={}; changes=[]
        for old,target,rename in plan:
            src=conn.execute('SELECT * FROM foods WHERE name=? AND retired=0',(old['name'],)).fetchone()
            dst=src if rename else conn.execute('SELECT * FROM foods WHERE name=? AND retired=0',(target['name'],)).fetchone()
            if not src or not dst: raise ValueError(f'食物不存在或已经迁移: {old["name"]}')
            for row, original in ((src,old),) if rename else ((src,old),(dst,target if target['name'] not in CORRECTIONS else next(x for x in json.loads(PLAN.read_text())[old['name']] if x['name']==target['name']))):
                if any(abs(float(row[k])-float(original[k]))>1e-8 for k in ('kcal100','protein100','fat100','carb100')): raise ValueError(f'基准已改变: {row["name"]}')
            ids[src['id']]=dst['id']
            print(f'组 {old["name"]} -> {target["name"]} ({"改名保留" if rename else "合并"})')
            # Existing target items must also be corrected where its source data changes.
            rows=conn.execute('SELECT * FROM items WHERE food_id IN (?,?) ORDER BY id',(src['id'],dst['id'])).fetchall() if target['name'] in CORRECTIONS else conn.execute('SELECT * FROM items WHERE food_id=? ORDER BY id',(src['id'],)).fetchall()
            for item in rows:
                vals=[item[k] for k in KEYS]
                protected=bool(item['manual'] or item['user_edited'])
                new=vals if protected or rename else [float(target[k+'100'])*item['grams']/100 for k in KEYS]
                updates.append((dst['id'],new,item['id']))
                if any(abs(a-b)>1e-9 for a,b in zip(vals,new)): affected.add(item['meal_id'])
                print('item',item['id'],'meal',item['meal_id'],'food',src['id'],'->',dst['id'],'grams',item['grams'],'old',*vals,'new',*new,'保留用户数值' if protected else '重算' if not rename else '仅改名')
                changes.append((item['meal_id'],new[0]-vals[0]))
            if args.apply:
                if rename: conn.execute('UPDATE foods SET name=? WHERE id=?',(target['name'],src['id']))
                else:
                    conn.execute('UPDATE aliases SET food_id=? WHERE food_id=?',(dst['id'],src['id']))
                    conn.execute('UPDATE items SET rough_match_food_id=? WHERE rough_match_food_id=?',(dst['id'],src['id']))
                    conn.execute('UPDATE foods SET retired=1 WHERE id=?',(src['id'],))
                if target['name'] in CORRECTIONS:
                    conn.execute('UPDATE foods SET kcal100=?,protein100=?,fat100=?,carb100=?,source=? WHERE id=?',(*CORRECTIONS[target['name']],dst['id']))
        for meal in sorted(affected):
            row=conn.execute('SELECT eaten_at,est_kcal FROM meals WHERE id=?',(meal,)).fetchone()
            total, protein, rough=conn.execute('SELECT coalesce(sum(kcal),0),coalesce(sum(protein),0),coalesce(max(rough),0) FROM items WHERE meal_id=?',(meal,)).fetchone()
            mealupdates=[x for x in updates if conn.execute('SELECT meal_id FROM items WHERE id=?',(x[2],)).fetchone()[0]==meal]
            delta=sum(next(x[1][0] for x in updates if x[2]==u[2])-conn.execute('SELECT kcal FROM items WHERE id=?',(u[2],)).fetchone()[0] for u in mealupdates)
            new=total+delta
            print(f'餐 {meal} {row["eaten_at"]} 旧估计={row["est_kcal"]} 旧items={total:.10f} 新估计={new:.10f} 差={new-(row["est_kcal"] or 0):+.10f} item差={delta:+.10f} 基线差={total-(row["est_kcal"] or 0):+.10f}')
        if args.apply:
            for fid,vals,iid in updates: conn.execute('UPDATE items SET food_id=?,kcal=?,protein=?,fat=?,carb=? WHERE id=?',(fid,*vals,iid))
            for meal in affected:
                total,protein,rough=conn.execute('SELECT coalesce(sum(kcal),0),coalesce(sum(protein),0),coalesce(max(rough),0) FROM items WHERE meal_id=?',(meal,)).fetchone()
                conn.execute('UPDATE meals SET est_kcal=?,est_kcal_low=?,est_kcal_high=?,est_protein=? WHERE id=?',(total,total*(.7 if rough else .85),total*(1.35 if rough else 1.15),protein,meal))
            assert not conn.execute('PRAGMA foreign_key_check').fetchall()
            conn.commit(); print('已提交；现在才能安装待安装种子并重启同步。')
        else:
            conn.rollback(); print('预演完成，数据库未修改。')
        print('受影响餐数',len(affected),'逐条 kcal 差合计',sum(x[1] for x in changes),'受处理 items',len(updates))
    except Exception:
        conn.rollback(); raise
    finally: conn.close()
if __name__=='__main__': main()
