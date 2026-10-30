# T100 决策报告：原图模型差异与压缩实验

**推荐：混合方案（本地压缩识别 + 关键餐经用户选择后用 GPT 复核）**；以 B 作为待验证的本地速度候选，所有结果可人工修改。前提是接受复核照片出本机；现有证据不足以证明混合方案或任何模型更准确。

## 关键事实

| 指标 | GPT 原图 | qwen 原图 C | 说明 |
|---|---:|---:|---|
| 平均条目数 | 2.75（55/20） | 3.05（58/19） | 分母不同；C 无有效响应按零则为 2.90（58/20） |
| 名称集合严格一致 | 参照 | 2/20 = 10% | 归一后集合相同；C 无有效响应算不一致，不是正确率 |
| 同名克重相对差中位数 | 分母 | 33.3% | 23 对；逐项等权，以 GPT 克数为分母，不是真实误差 |
| 主观更合理 | 8 张 | 1 张 | 另 11 张难分；判断来自生成 GPT 读数的同一 GPT |

## 这次数据改变了什么

原图之间名称严格一致仅 10%，同名项重量相差中位数 33.3%；说明 C **不能作为可靠的准确性真值**，并不证明 C 随重复运行不稳定：C 两次在 19 张有效图上输出相同，但同环境重复不足以证明普遍稳定。
上一版“95%→60%”分别是 C 自比与 B 相对 C 的名称一致率，C 的 95% 实际是 19 张自比加 1 张无效响应的规则结果；它衡量模型对不同处理输入的自我一致性，**不是哪个更准**。以 C 当基准可能高估或低估压缩对真实准确性的影响；实验组配置记录也不完整，不能把差异全部归因压缩。判断准确性必须有独立人工标注与称重真值，目前没有。

## 统计分析

以下是探索性分析，均为双侧检验；同名项经食物库归一后每图合并，以 GPT 为比较基准。不同食物出自同一照片，不能把它们都视作独立照片。原题提到 33 对，但按 T99 已定义的严格归一口径复算为 **23 对、12 张图**；不能将未匹配的项补作零差。

- **差异分布**：绝对差中位 40 g，四分位区间（IQR）20–65 g，P90 为 96 g；相对差中位 33.3%，IQR 18.3%–50.0%，P90 50.0%。IQR 是中间一半数据的范围；P90 是 90% 的值不超过的插值位置。两者仅反映两模型间差异。
- **相对差直方图**（每格 1 项；边界依次为 [0,10)、[10,20)、[20,30)、[30,50]、>50%，避免 50% 漏计）：

```text
0–<10%   ██           2
10–<20%  ████         4
20–<30%  ████         4
30–50%   ███████████ 11
>50%     ██           2
```

- **方向**：23 项中 qwen 高 13、低 8、相同 2。以每张图的同名项有符号相对差中位数为单位，12 张图的中位数为 +13.8%；双侧 Wilcoxon 符号秩，正秩和 53、负秩和 25，精确符号置换 p=0.293。未发现系统性偏高或偏低的充分证据，且检验依赖图片独立和差分大致对称；未显著不等于无偏。逐项检验 p=0.324 仅供参考，因同图食物不独立。
- **口径举例**：26988612 的牛肉 GPT 100 g、qwen 150 g，而米粉 200 g 对 100 g；同一碗中方向相反。187b7a7f 的“鸡肉”130 对 150 g 被映射成“鸡胸肉（生）”，不代表实际是生重；46f6d169 的薯条 180 对 300 g，GPT 对拼盘肉注明去骨估计。汤汁、熟生重或可食部口径可能影响比较，但记录不足以证明它们造成差异。
- **条目数**：19 张 C 有效图配对，qwen−GPT 平均 +0.21 条，中位 0；Wilcoxon 去掉 9 个零差后正秩和 34、负秩和 21，精确 p=0.561；配对标准化均差 dᶻ=0.19，差异不显著。将唯一 C 无效图按零作敏感性分析，20 图均差 +0.15 条、p=0.704；无效不等于真正零项，因此主分析排除该图。
- **名称一致率不确定性**：2/20 的 Wilson 95% 置信区间为 **2.8%–30.1%**，宽约 27.3 个百分点。若图片是独立且具有代表性的抽样，该区间表示抽样不确定性；本次方便样本不保证代表目标人群，也不能消除归一规则偏差。
- **样本量**：若目标是检出两模型在每图有符号相对差的**平均值**为 20 个百分点，假设图片独立、近似正态，沿用本样本 12 图的标准差 30.5 个百分点、双侧 α=0.05、80% 检验力，正态近似 n≈(1.96+0.84)²×30.5²/20²=18.2，即至少 **19 张可比较图**。本次仅 12/20 图有同名项，若未来可比率仍约 60%，需约 32 张总图；标准差和可比率很不稳定，且小样本 t 检验、非正态、分层及多重校正通常需要更多。95% 置信水平本身不等于 95% 检验力；这不是检出真实误差或证明准确性的样本量。
- **多重比较**：名称、重量方向、条目数若作为同一组预先指定的确认性终点，要控制多重比较；保守 Bonferroni 把每项 α 设为 0.05/3≈0.0167，或预先指定主终点。名称这里是单一比例区间而非优劣假设检验，不把 10% 的区间误称 p 值；方向和条目数 p 均远大于校正阈值。本报告为探索性，不把事后最小 p 当定论。

## 方案与取舍

| 方案 | 用户会经历什么 | 准确性证据 | 速度 | 风险 |
|---|---|---|---|---|
| C 本地原图直传 | 原图上传给本机服务、本地识别并手动核对 | 无称重真值；与 GPT 原图严格一致 2/20 | 识别中位 21.9 秒 | 照片留本机；流量、存储较大；归档“原图”非相机原片 |
| A/B/E 本地压缩 | 图像经处理后本地识别并手动核对 | 相对 C 名称一致 65%/60%/50%，不代表准确率；参数记录不全 | 识别中位 24.2/9.1/14.1 秒 | 照片留本机；编码变化可能改变输出，B 最快但未证明质量达标 |
| 混合：本地识别，关键餐 GPT 复核 | 本地先出结果，用户选择关键餐上传 GPT，并比较、修正 | GPT 主观 8 比 1，存在自评偏差；混合流程未实测，无法保证更准 | 本地先出；云端新增等待，GPT 延迟和成本未测 | **复核照片出本机是决策红线**；涉及云服务及隐私，可能增加费用，也可能出现两者都错或重复计重 |

速度为 T96 设备和运行条件下的识别中位数，不是手机端到端承诺；云端复核需明确展示上传对象并获得用户选择。

## 我的建议何时改变

如果能接受所选照片上云，先试混合方案：B 提供较快的本地初稿，复杂餐、重要餐或结果存疑时选择 GPT 复核，再由用户确认；这只是风险管理方案，不是已经验证的准确性提升。若**不能接受任何照片离开本机**，选 C 作为保留图像信息的本地待验证基线，接受约 22 秒中位识别及人工核对；若速度优先且愿意承担尚未量化的质量风险，可试 B。若独立盲测发现 B 准确性达标且与 C 相当，可转 B；若 GPT 经人工称重验证显著更好且成本、延迟可接受，可扩大云端使用。

## 最强局限及下一步

GPT 既生成读数又作主观裁判，有自我偏好；20 张是方便样本，源图是归档图而非相机原片；无人工称重真值；GPT 无延迟与成本数据；名称归一会把“鸡肉”映射为“鸡胸肉（生）”、把“咖喱肉”映射为“咖喱牛肉饭”，可能制造或掩盖差异。严格名称一致受粒度和保守留空影响，23 对只覆盖共同名称，遗漏和错名不计入重量分布。下一步应采集独立真实照片，预先约定食物粒度、可食部、生熟与汤汁口径，由独立人员盲标并称重，以照片为单位比较各方案，测云端延迟、费用及隐私流程。

## 附录：复算脚本

在项目根运行 `python3`，使用标准库、当前 `app.services.nutrition` 和只读 `data/dietcal.db`；输入为两份 JSONL。数据库或匹配代码变化会改变匹配结果，脚本断言 23 对及 2/20，以发现口径变化。P90/IQR 采用线性插值；精确符号置换对并列秩采用平均秩，零差剔除。

```python
import collections as C, json, math, re, sqlite3, statistics as S
from app.services.nutrition import match_food, normalize_name
conn = sqlite3.connect('file:data/dietcal.db?mode=ro&immutable=1', uri=True)
conn.row_factory = sqlite3.Row
gpt = {x['filename']: x for x in map(json.loads, open('docs/T99_RAW_GPT_C.jsonl'))}
raw = map(json.loads, open('docs/T96_RAW.jsonl'))
qwen = {re.search(r'([0-9a-f]{32})', x['source']).group(1)[:8]: x
        for x in raw if x['group'] == 'C' and x['run'] == '1'}
def norm(items):
    d = C.defaultdict(float)
    for item in items:
        row, *_ = match_food(conn, item['name'])
        d[row['name'] if row else normalize_name(item['name'])] += item['grams']
    return d
def quantile(values, q):
    a = sorted(values); pos = (len(a)-1)*q; i = int(pos)
    return a[i] + (a[min(i+1, len(a)-1)]-a[i])*(pos-i)
def wilcoxon(values):
    v = [x for x in values if abs(x) > 1e-10]; a = sorted(abs(x) for x in v)
    rank = {x: (a.index(x)+1+a.index(x)+a.count(x))/2 for x in set(a)}
    r = [round(2*rank[abs(x)]) for x in v]  # 两倍秩，便于整数枚举
    plus = sum(y for x, y in zip(v, r) if x > 0); dist = C.Counter({0: 1})
    for y in r:
        new = dist.copy()
        for k, n in dist.items(): new[k+y] += n
        dist = new
    tail = min(plus, sum(r)-plus)
    return len(v), plus/2, (sum(r)-plus)/2, min(1, 2*sum(n for k,n in dist.items() if k <= tail)/2**len(v))
pairs, counts, equal = [], [], 0
for key, g in gpt.items():
    p = qwen[key].get('parsed'); valid = bool(p and p.get('items'))
    a, b = norm(g['items']), norm(p['items']) if valid else {}
    equal += bool(valid and set(a) == set(b))
    counts.append((len(g['items']), len(p['items']) if valid else None))
    pairs.extend((key, name, a[name], b[name]) for name in a.keys() & b.keys())
assert len(pairs) == 23 and equal == 2 and len(counts) == 20
absolute = [abs(q-g) for _,_,g,q in pairs]
relative = [100*abs(q-g)/g for _,_,g,q in pairs]
for label, v in [('g', absolute), ('%', relative)]:
    print(label, 'Q1 median Q3 P90:', [quantile(v, x) for x in (.25,.5,.75,.9)])
print('bins:', [sum(f(x) for x in relative) for f in
      (lambda x:x<10, lambda x:10<=x<20, lambda x:20<=x<30,
       lambda x:30<=x<=50, lambda x:x>50)])
by_image = C.defaultdict(list)
for key, name, g, q in pairs: by_image[key].append(100*(q-g)/g)
v = [S.median(x) for x in by_image.values()]
print('direction per image:', len(v), S.median(v), S.stdev(v), wilcoxon(v))
print('direction per item:', wilcoxon([q-g for _,_,g,q in pairs]))
d = [q-g for g,q in counts if q is not None]
print('count:', len(d), S.mean(d), S.median(d), S.mean(d)/S.stdev(d), wilcoxon(d))
d0 = [(q if q is not None else 0)-g for g,q in counts]
print('count missing as zero:', S.mean(d0), wilcoxon(d0))
z, n, p = 1.95996398454, 20, equal/20
center = (p+z*z/(2*n))/(1+z*z/n)
half = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
print('Wilson:', center-half, center+half)
need = (1.96+.84)**2*S.stdev(v)**2/20**2
print('sample size:', need, math.ceil(need), math.ceil(math.ceil(need)/(len(v)/20)))
```
