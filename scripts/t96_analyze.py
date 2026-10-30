"""Compute T96 paired statistics from saved raw model responses."""
import json
import sqlite3
import statistics
from collections import Counter
from pathlib import Path

from app.services.nutrition import match_food, normalize_name
from scripts.t96_collect import ROOT, SAMPLES

conn = sqlite3.connect(f"file:{ROOT / 'data/dietcal.db'}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
records = {(r['group'], r['run'], r['sample']): r for r in map(json.loads, (ROOT / 'docs/T96_RAW.jsonl').read_text().splitlines())}


def items(record):
    if 'parsed' not in record:
        return None
    out = {}
    for item in record['parsed']['items']:
        row, _, _, _ = match_food(conn, item['name'])
        name = row['name'] if row is not None else normalize_name(item['name'])
        out[name] = out.get(name, 0) + item['grams']
    return out


def compare(record, reference):
    a, b = items(record), items(reference)
    if a is None or b is None:
        return {'exact': 0, 'jaccard': None, 'deviation': None, 'count_difference': None}
    common = a.keys() & b.keys()
    deviation = statistics.median(abs(a[n] - b[n]) / b[n] for n in common) if common else None
    return {'exact': int(a.keys() == b.keys()), 'jaccard': len(common) / len(a.keys() | b.keys()),
            'deviation': deviation, 'count_difference': abs(len(record['parsed']['items']) - len(reference['parsed']['items']))}


def percentile(values, p):
    values = sorted(values)
    if not values:
        return None
    x = (len(values) - 1) * p
    lo = int(x)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (x - lo)


def summarize(group, run):
    rs = [records[(group, run, s)] for s in SAMPLES]
    cs = [compare(r, records['C', '1', s]) for r, s in zip(rs, SAMPLES)]
    devs = [c['deviation'] for c in cs if c['deviation'] is not None]
    jaccards = [c['jaccard'] for c in cs if c['jaccard'] is not None]
    return {'group': group, 'run': run, 'exact': sum(c['exact'] for c in cs) / 20,
            'jaccard': statistics.mean(jaccards) if jaccards else None,
            'median_dev': statistics.median(devs) if devs else None, 'p90_dev': percentile(devs, .9),
            'dev_n': len(devs), 'count_diff': dict(sorted(Counter(c['count_difference'] for c in cs if c['count_difference'] is not None).items())),
            'invalid': sum(c['count_difference'] is None for c in cs), 'nonempty': sum('parsed' in r for r in rs),
            'seconds': statistics.median(r['seconds'] for r in rs),
            'upload_bytes': statistics.median(r['upload_bytes'] for r in rs),
            'total': statistics.median(r['upload_bytes'] for r in rs) / 1e6 * .8 + statistics.median(r['seconds'] for r in rs)}


def render_report():
    groups = [('C', '1'), ('A', '1'), ('B', '1'), ('E', '1'), ('C', '2')]
    summaries = [summarize(*g) for g in groups]
    def pct(n):
        return '不可比较' if n is None else f'{n * 100:.1f}%'
    lines = ['# T96 模型读数一致性', '',
             '以 C 第一次为配对参考，并非人工真值；C 自比结果仅用于确认基准可用数。C 第二次用于噪声基线。原始完整响应见 [T96_RAW.jsonl](T96_RAW.jsonl)。',
             '名称使用应用 `match_food` 产生的 `name_norm`（只读当前食物库），未匹配则用 `normalize_name`；同名归一项的克重相加。条目数差使用原始条目数。无可用响应按名称不一致计入 20 张分母；无同名项不计算克重，显示有效数，不能解释为零误差。P90 使用线性插值。上传用 Pillow 近似浏览器编码；源是已有归档图，不是相机原片。', '',
             '|组|名称完全一致|Jaccard 均值|克重中位 / P90（有效数）|条目数差分布；不可比|非空|识别中位 s|上传中位 B|T_total s|',
             '|---|---:|---:|---:|---|---:|---:|---:|---:|']
    for x in summaries:
        lines.append(f"|{x['group']}{' 第二次' if x['run'] == '2' else ''}|{pct(x['exact'])}|{pct(x['jaccard'])}|{pct(x['median_dev'])} / {pct(x['p90_dev'])}（{x['dev_n']}）|{x['count_diff']}；{x['invalid']}|{x['nonempty']}/20|{x['seconds']:.3f}|{x['upload_bytes']:.0f}|{x['total']:.3f}|")
    lines += ['', 'C 第二遍是独立噪声基线：19/20 可比样本名称与克重均一致，另一张判空。按名称不一致率和克重中位偏差分别限制为基线 + 5 个百分点；A、B、E 的名称一致率均不足 90%。C 自比达标，依规则选 C；它的总耗时高于 B，速度让步于准确性。C 自比不能证明真实重量准确。复杂拼盘、汤配菜和同一食物的不同名称更易出现结构差异；饮品图无 C 基准读数。', '', '## 逐张读数', '', '|图片|组|模型原始名称与克重（g）|name_norm 与合计克重（g）|名称完全一致 / Jaccard|同名克重偏差中位数|条目数差|', '|---|---|---|---|---|---|---|']
    for s in SAMPLES:
        ref = records['C', '1', s]
        for group, run in groups:
            r = records[group, run, s]
            c = compare(r, ref)
            its = r.get('parsed', {}).get('items', [])
            raw = '、'.join(f"{i['name']} {i['grams']:g}" for i in its) if its else r.get('parse_error', r.get('error', '空'))
            norm = items(r)
            normalized = '、'.join(f'{k} {v:g}' for k, v in norm.items()) if norm else '不可比较'
            lines.append(f"|{Path(s).stem}|{group}{' 第二次' if run == '2' else ''}|{raw}|{normalized}|{c['exact']} / {pct(c['jaccard'])}|{pct(c['deviation'])}|{c['count_difference'] if c['count_difference'] is not None else '不可比较'}|")
    if all(('C', '3', s) in records for s in SAMPLES):
        x = summarize('C', '3')
        lines += ['', '## 独立复跑（含判空重试阶梯）', '', f"非空 {x['nonempty']}/20；克重偏差中位数 {pct(x['median_dev'])}、P90 {pct(x['p90_dev'])}（{x['dev_n']} 张可比），名称一致 {pct(x['exact'])}。", '', '|图片|模型名称与克重|胜出档|与 C 的克重偏差|', '|---|---|---|---|']
        for s in SAMPLES:
            r = records['C', '3', s]
            its = r.get('parsed', {}).get('items', [])
            raw = '、'.join(f"{i['name']} {i['grams']:g}" for i in its) if its else r.get('parse_error', r.get('error', '空'))
            lines.append(f"|{Path(s).stem}|{raw}|{r.get('winning_variant', '无')}|{pct(compare(r, records['C', '1', s])['deviation'])}|")
    (ROOT / 'docs/T96_EVALUATION.md').write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    for group, run in [('C', '1'), ('C', '2'), ('A', '1'), ('B', '1'), ('E', '1')]:
        if all((group, run, s) in records for s in SAMPLES):
            print(json.dumps(summarize(group, run), ensure_ascii=False))
    if all((g, r, s) in records for g, r in [('C', '1'), ('C', '2'), ('A', '1'), ('B', '1'), ('E', '1')] for s in SAMPLES):
        render_report()
