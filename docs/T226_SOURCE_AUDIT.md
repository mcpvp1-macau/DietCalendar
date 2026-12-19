# T226 牛肉种子库来源审计

营养值均按每 100 g 可食部计算。生料按烹调前重量，带骨牛尾和肋排只计可食组织。新增 26 条，蛋白类 219 → 245 条，全库 1260 → 1286 条。原有条目的名称、营养值、来源和默认份量沿用原值。

新增来源分布为 USDA 9、MEXT 2、商品标签（未核实） 2、EST 6。另有台湾食药署 TFDA 3、《中国食物成分表》第 6 版 CFCT6 1、德国联邦食品成分表 BLS 2、捷克食物成分库 CZFCDB 1。USDA 由 SR Legacy CSV 的 FDC ID 和营养素编号 1008、1003、1004、1005 核对。MEXT 使用普通蛋白质、总脂质和总碳水列。官方样品按表列值入库，平台项给出具体商品，EST 逐条注明换算或替代依据。可靠度描述的是数据对该条目适用范围的代表性。 [USDA 数据下载](https://fdc.nal.usda.gov/download-datasets/) · [TFDA 原始数据目录](https://data.gov.tw/dataset/8543) · [TFDA 样品下载镜像](https://www.opendata.vip/research/food-nutrients)

## 新增条目

| 名称 | kcal | 蛋白质 g | 脂肪 g | 碳水 g | 来源和取值口径 | 可靠度 |
|---|---:|---:|---:|---:|---|---|
| 牛小排（生） | 335 | 15.6 | 29.8 | 0.2 | TFDA 去骨美牛牛小排生样品，直接采用原值。商品名称按 USMEF 区分肋段牛小排与肩胛小排。 [I0100103](https://www.opendata.vip/notes/nutrientContentInfo/I0100103) | 高 |
| 牛胸肉（生） | 253 | 18.42 | 19.06 | 0.56 | USDA 整块 brisket，生，含可分离瘦肉与脂肪，外脂修到 1/8 英寸，各等级合计。胸肌对应 GB/T 27643 §3.10。 [FDC 168664](https://fdc.nal.usda.gov/food-details/168664/nutrients) | 高 |
| 肩胛小排（生） | 240 | 17.22 | 19.03 | 0 | USDA 去骨 chuck short ribs，生，Choice 级，外脂修到 0 英寸，含可分离瘦肉与脂肪。肩胛段独立取样。 [FDC 170827](https://fdc.nal.usda.gov/food-details/170827/nutrients) | 高 |
| 里脊芯（生） | 132.28 | 21.16 | 4.41 | 0 | 商品标签（未核实），Pre 原切牛里脊中段，配料为牛肉。28 oz 共 7 份，即每份 4 oz（113.398 g）。原标每份 150 kcal、24 g 蛋白、5 g 脂肪，乘以 100/113.398。商品页未列碳水，按未调味里脊 USDA 的 0 g 计。 [UPC 0086000080336](https://www.kingsoopers.com/p/pre-beef-center-cut-tenderloin-roast/0086000080336) · [FDC 171767](https://fdc.nal.usda.gov/food-details/171767/nutrients) | 中 |
| 臀肉（生） | 145 | 21.65 | 6.5 | 0 | USDA 新西兰 rump centre，生，含可分离瘦肉与脂肪，取牛臀肉中心切块样品。 [FDC 174750](https://fdc.nal.usda.gov/food-details/174750/nutrients) | 中 |
| 牛霖肉（生） | 151 | 20.48 | 7.01 | 0 | USDA round tip，亦称 knuckle，生，含可分离瘦肉与脂肪，外脂修到 0 英寸，各等级合计。取膝圆整体，范围见 GB/T 27643 §3.13。 [FDC 169470](https://fdc.nal.usda.gov/food-details/169470/nutrients) · [加拿大牛肉部位指南](https://canadabeef.ca/carcass/) | 高 |
| 米龙（生） | 124 | 23.49 | 3.34 | 0 | USDA top round，生，无骨、外脂修到 0 英寸，含可分离瘦肉与脂肪，各等级合计。采用 GB/T 27643 §3.12 的 topside 口径。 [FDC 171743](https://fdc.nal.usda.gov/food-details/171743/nutrients) | 高 |
| 大黄瓜条（生） | 142 | 21.59 | 5.53 | 0 | USDA outside round，生，外脂修到 0 英寸，含可分离瘦肉与脂肪，各等级合计。对应 GB/T 27643 §3.14 的外侧扁肉，主要是臀股二头肌。 [FDC 173371](https://fdc.nal.usda.gov/food-details/173371/nutrients) | 高 |
| 金钱腱（后腱芯，生） | 139 | 19.8 | 6 | 0 | TFDA 生牛后腿腱子心 heel muscle 样品原值。市售金钱腱也可指前腱商品，本条名称限定后腱芯。 [I0108301](https://www.opendata.vip/notes/nutrientContentInfo/I0108301) · [Golden Coin / Heel Muscle 商品切割定义](https://eatersmarket.sg/shop/chilled-meats/beef/brazilian-golden-coin-heel-muscle-coin-shank/) | 中 |
| 牛蹄筋（生） | 151 | 34.1 | 0.5 | 2.6 | CFCT6，北京生牛蹄筋样品。中疾控页面可核对宏量和 642 kJ，151 kcal 按第 6 版转录的千卡列。 [中疾控条目 831](https://nlc.chinanutri.cn/fq/foodinfo/831.html) · [第 6 版 082109](https://foodsect.com/d/1932-zhong-guo-shi-wu-cheng-fen-biao-biao-zhun-ban-di-6-ban-neng-liang-he-shi-wu-yi-ban-ying-yang-cheng-fen) | 高 |
| 牛板筋（生） | 152.4 | 38.1 | 0 | 0 | EST，采用去除周围组织的成年牛颈韧带。表 1 实测水分 56.5%，干基胶原 16.3%、不溶性弹性蛋白 71.3%。湿基可量化的两种结构蛋白为 43.5×(16.3%+71.3%) ≈ 38.1 g。其余干物质构成未知，脂肪、碳水暂按 0，热量按 4×38.1 计。这是修净样品的近似，未计附着肥肉，且组织蛋白质量与通用热量系数无法反映弹性蛋白的实际消化利用率。 [Jackson 等表 1](https://portlandpress.com/biochemj/article-pdf/96/3/813/704898/bj0960813.pdf#page=2) · [INAC 6273](https://uruguaymeats.uy/wp-content/uploads/2024/05/Manual-Cortes-de-Carne_-CHING-DIGITAL-2023-12-18-1.pdf#page=153) | 低 |
| 牛肚（熟） | 94 | 11.71 | 4.05 | 1.99 | USDA plain tripe，炖煮后的可食牛胃，原条目未注明单个胃室。 [FDC 174769](https://fdc.nal.usda.gov/food-details/174769/nutrients) | 高 |
| 牛百叶（生） | 57 | 11.7 | 1.3 | 0 | MEXT 生第三胃（瓣胃），采用总碳水列 0 g。毛肚按中国常见的瓣胃用法收录，市场也有把瘤胃叫毛肚的用法，确认是瓣胃时使用此条。 [MEXT 11096](https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11096_7) · [INAC 6154](https://uruguaymeats.uy/wp-content/uploads/2024/05/Manual-Cortes-de-Carne_-CHING-DIGITAL-2023-12-18-1.pdf#page=149) · [毛肚称呼对照](https://health.people.com.cn/n1/2019/0704/c14739-31213322.html) | 高 |
| 牛大肠（生） | 150 | 9.3 | 13 | 0 | MEXT 八订增补版的生牛大肠，组别单列直肠，本条取大肠中的结肠口径。 [MEXT 11099](https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11099_7) | 高 |
| 牛血（生） | 72 | 17.8 | 0.13 | 0 | BLS 原生牛血，照录能量和可利用碳水列，适用于未兑水、未凝固的鲜牛血。 [U209100](https://blsdb.de/food?foodId=38377&token=UNQM-02IT-HWWM-48U6-09V9-7H6P-UB0S-PH3R) | 高 |
| 牛骨髓（生） | 779.4 | 1 | 86 | 0.35 | EST，Weston A. Price Foundation 委托 Eurofins 分析的生牛股骨髓，宏量沿用样品值，能量由 4×1+9×86+4×0.35 求得。样品来自单一牧场，适用口径为刮取的生股骨髓。 [牛骨髓检测结果](https://www.westonaprice.org/health-topics/bone-marrow-nutrient-benefits/) | 中 |
| 牛颊肉（生） | 105 | 21.3 | 2.2 | 0 | CZFCDB 生牛脸颊肉，去骨、去皮、部分修脂，取公布的能量、蛋白质、脂肪和可利用碳水。 [FCDB 1129](https://www.nutridatabaze.cz/en/food/?id=1129) | 高 |
| 牛颈肉（生） | 149 | 19.25 | 8.05 | 0 | BLS 生牛颈／颈背肉，采用该部位的表列能量与宏量。牛颈和邻近的上脑按不同分割记录。 [U231100](https://blsdb.de/food?foodId=39091&token=WXJ6-FZ1F-H3H0-1F72-NSVK-O3QX-DWRN-PXFU) | 中 |
| 牛舌根（生） | 261.3 | 13.8 | 22.9 | 0 | EST，Warren 表 1 解冻、去皮并修去可见脂肪与结缔组织的牛舌后段，实测湿基蛋白 13.8、脂肪 22.9。碳水未单列，按未加配料的舌肌近似为 0，热量 4×13.8+9×22.9。贸易货号 6040 还可包含喉周软组织，本条指餐饮用牛舌后段的舌肌。 [论文表 1，第 42 页](https://openscholar.uga.edu/record/5948/files/WarrenSarahMS.pdf#page=51) · [UNECE 6040](https://unece.org/fileadmin/DAM/trade/agr/standard/meat/e/CoProducts_2008_e_Master.pdf#page=20) | 中 |
| 牛心管（生） | 61 | 12 | 1.4 | 0 | EST，按冷冻鲜亚牛主动脉公开标签 61/12/1.4/<1，碳水缺精确值，按 0 近似时反算 60.6 kcal。样品有冰衣，录入按去冰衣的可食部口径使用，标签代表性有限。 [EAN 5060960686107](https://umefood.dk/en/hotpot/6335-fresh-asia-beef-aorta-500g-5060960686107.html) · [Foyle 部位规格 310110712](https://www.foylefoodgroup.com/wp-content/uploads/2021/07/FFG_ProductSpecChina_Cover_WEB.pdf#page=47) | 低 |
| 牛胸腺（生） | 236 | 12.18 | 20.35 | 0 | USDA 生牛胸腺，器官和状态均与条目一致。 [FDC 170194](https://fdc.nal.usda.gov/food-details/170194/nutrients) | 高 |
| 雪花牛肉（生） | 331 | 16.92 | 29.15 | 0.13 | EST，以生澳洲和牛 M9 外脊去除可分离脂肪后的样品代表高肌内脂肪商品，采用这组样品原值。雪花是油花描述，部位、牛种、等级和外脂厚度均可变化。 [FDC 171736](https://fdc.nal.usda.gov/food-details/171736/nutrients) | 低 |
| 涮牛肉片（生） | 250 | 19.1 | 18.7 | 0 | TFDA 市售冷冻牛肉火锅片的分析集合，采用明确的火锅片样品组 I01101，涵盖该表中的四种部位薄片。这组数值用于部位未标明的涮用薄片。 [I01101](https://www.opendata.vip/notes/nutrientContentInfo/I01101) | 中 |
| 牛肉卷（生） | 353 | 18.3 | 28.5 | 0.4 | 商品标签（未核实），功夫 400 g 冷冻牛肉卷商品页每 100 g 标示值，配料 100% 牛肉。适用范围为此类纯牛肉高脂卷。 [EAN 5060284559880](https://pongmarket.se/zh/%E7%89%9B%E8%82%89%E5%8D%B7%C2%A0%E9%80%82%E7%94%A8%C2%A0%E7%81%AB%E9%94%85-%E7%83%A4/) | 低 |
| 原切牛排（生） | 226.98 | 21.31 | 15.75 | 0 | EST，原切描述加工方式。等重汇总同一论文表 1 的四个生样本，顺序为板腱、西冷、肉眼、牛柳，蛋白依次为 23.73/21.60/18.47/21.43，脂肪为 10.67/25.83/22.17/4.33。未调味肉的碳水按 0，使用未舍入的均值 21.3075 和 15.75 按 4/9/4 算热量。等重仅定义该估算，部位已知时可搜具体部位。 [《不同部位原切牛排品质对比分析》表 1](https://base.xml-journal.net/cn/article/doi/10.13386/j.issn1002-0306.2022070109) | 低 |
| 合成牛排（生） | 309 | 16.5 | 27 | 0 | USDA 生牛肉切碎后成型的薄切排，原值照录。本条以无裹粉、无酱汁的成型牛肉为口径。含填充物、腌汁或其他肉种的产品配方另计。 [FDC 170600](https://fdc.nal.usda.gov/food-details/170600/nutrients) | 中 |

## 别名修改清单

“空”对应 CSV 空字段。新增条目的初始别名随 CSV 行交付，下表记录 14 条既有记录的改前和改后。

| 旧条目 | 改前 | 改后 |
|---|---|---|
| 牛排 | 牛扒\|西冷\|菲力 | 牛扒 |
| 牛里脊 | 牛柳 | 空 |
| 菲力（生） | 空 | 牛柳\|牛里脊（生）\|腓力\|Fillet\|Tenderloin |
| 西冷（生） | 沙朗（生） | 沙朗（生）\|沙朗\|外脊\|纽约客\|Striploin |
| 眼肉（生） | 肋眼（生） | 肋眼（生）\|肋眼\|肉眼\|Ribeye |
| 上脑（生） | 空 | 牛上脑\|High Rib\|Chuck Eye Roll |
| 板腱（生） | 空 | 牛板腱\|板腱肉\|牡蛎肉\|Oyster Blade\|Top Blade |
| 牛腩（生） | 空 | 牛腩肉\|腩肉\|牛腩块 |
| 牛腱（生） | 牛腱子 | 牛腱子\|腱子\|腱子肉\|Beef Shank |
| 牛肋条（生） | 空 | 肋骨条\|肋间肉\|Rib Finger |
| 牛尾（生） | 空 | 牛尾骨\|Oxtail |
| 牛舌（生） | 空 | 舌头\|牛舌头\|Beef Tongue |
| 牛心（生） | 空 | 心脏\|牛心脏\|Beef Heart |
| 牛肝（生） | 空 | 肝脏\|牛肝脏\|Beef Liver |

- 原有 250 kcal 牛排只保留「牛扒」。裸词「西冷」「菲力」由各自生品的主名匹配。「牛里脊」是旧条目的主名，仍能按原名找到 120 kcal 条目。「牛柳」只归菲力生品，带状态的「牛里脊（生）」也可选择该生品。 [USMEF 牛肉分切指南](https://www.usmef.org.tw/beefcuts) · [旧条目的来源审计](T200_SOURCE_AUDIT.md)
- 上脑已有，牛上脑归同一条。肩胛肉和整块 Chuck Roll 的范围更大。板腱对应 Top Blade / Oyster Blade，Flat Iron（平铁）通常指板腱沿中筋修分后的专门规格，Chuck Blade 也有更宽用法。外脊、纽约客和 Striploin 归西冷，裸词 Sirloin 随地区也可指后腰脊等其他分割。旧西冷营养源 FDC 168726 是美国分割的 top sirloin。本次仅修别名，并用 TFDA 去骨纽约客样品 200/21.3/12/0 复核旧值 201/20.3/12.71/0，各项相对差均在 10% 内。 [GB/T 27643 §3 与附录 C](https://cmsfiles.zhongkefu.com.cn/roulei/upload/roulei/6319b51d98cb5.pdf) · [加拿大分割手册](https://inspection.canada.ca/en/food-labels/labelling/industry/meat-and-poultry-products/meat-cuts/beef) · [TFDA I0106101](https://www.opendata.vip/notes/nutrientContentInfo/I0106101)
- 牛腩块是生牛腩的块状销售名，牛腱子指通用牛腱。指定腱芯的金钱腱另有条目。牛筋归蹄筋，牛板筋指颈韧带。黄瓜条按任务约定归大黄瓜条，小黄瓜条是另一块肌肉。 [GB/T 27643 §3.14–3.17](https://cmsfiles.zhongkefu.com.cn/roulei/upload/roulei/6319b51d98cb5.pdf#page=4) · [中科院牛筋条目](https://sioc.cas.cn/kxcb/kxtp/tryw/202301/t20230112_6598942.html) · [INAC 6200 与 6273](https://uruguaymeats.uy/wp-content/uploads/2024/05/Manual-Cortes-de-Carne_-CHING-DIGITAL-2023-12-18-1.pdf#page=153)
- 牛小排用「牛短肋」表达肉块，避免「短肋骨」被用于只称裸骨的记录。牛肋条是肋间肉，旧值来自 FDC 170826 肩胛小排代理样本，本次沿用旧营养，补正检索词。TFDA 有直接分析的两个牛肋条样品（225/18.6/16.2/1.1 和 358/15.7/32.3/0.3），反映修脂差异。牛尾骨按带肉牛尾售卖名称理解，营养只对应牛尾可食部。 [IMPS 123D 与 124A/B](https://www.ams.usda.gov/sites/default/files/media/IMPS_100_Fresh_Beef%5B1%5D.pdf#page=42) · [TFDA I0100201](https://www.opendata.vip/notes/nutrientContentInfo/I0100201) · [TFDA I0100202](https://www.opendata.vip/notes/nutrientContentInfo/I0100202) · [生牛尾样品，表 3](https://doi.org/10.3390/nu16183104)
- 「牛肉片」仍指旧条目的通用切片。明确写涮用的薄片与火锅卷各有成品规格，分别用公开火锅薄片集合和有明确配料的卷状产品作依据。原切与合成条目使用「原切牛排」「合成牛排」作为搜索词，裸词「牛排」对应旧条目。

## 验收和历史同值

- 本批新增任意条目与全库任意另一条的精确 (kcal, 蛋白质, 脂肪) 重合组数为 **0**。名称与别名按跨行 NFKC、去两端空格、忽略英文大小写核对，冲突 **0**。
- 4/9/4 计算为 `abs(4P + 9F + 4C - kcal) / kcal`。新增超 12% **0**，最大 **6.15%**（牛肉卷）。全库按原有酒类和高纤维豁免检查，超限 **0**。
- 全库历史同值 **124 组 → 124 组**。其中蛋白类的既有牛肉原料涉及下列三组，均先于 T226。这些历史组无法凭相同数值推断为等价食物。保留本次只补旧条目别名的范围。

| 既有组（kcal / 蛋白质 / 脂肪） | 条目 | 原因与核查 |
|---|---|---|
| 180 / 18 / 12 | 鸡翅、牛腩（生）、牛肉末 | 三条历史 EST 默认值数值相同。鸡翅与牛肉、胸腹切块与绞制牛肉是不同食材，缺少支持等值的测定记录。 |
| 125 / 20 / 5 | 牛腱（生）、鸡腿肉（去皮生） | 两条历史 EST 默认值撞值，肌群及畜种不同，缺少支持等值的测定记录。 |
| 332 / 14.35 / 30 | 肥牛片（生）、牛肉末（肥生） | 历史肥牛片 EST 直接借用 70% 瘦肉牛绞肉，牛肉末才是该测定的对象。 [T200 肥牛片说明](T200_SOURCE_AUDIT.md) · [FDC 168652](https://fdc.nal.usda.gov/food-details/168652/nutrients) |

独立 `DATA_DIR` 先装入旧种子，再由 Uvicorn 启动两次，`/healthz` 均返回 HTTP 200。同步日志中的「更新」是已有记录进入 upsert 的数量，实际变动 14 条旧别名。SQLite 核对了全部 1260 条旧记录的 ID，重复启动后种子表数据完全一致。

```text
种子库同步：新增 26 / 更新 1260 / 删除 0 / 退役 0
种子库同步：新增 0 / 更新 1286 / 删除 0 / 退役 0
```

## 公开值抽查

四列顺序为 kcal、蛋白质、脂肪、碳水，均为每 100 g 可食部。这五条的四项偏差均为 0%。

| 条目 | 种子记录 | 来源公开值 | 来源 |
|---|---|---|---|
| 牛小排（生） | 335 / 15.6 / 29.8 / 0.2 | 335 / 15.6 / 29.8 / 0.2 | [TFDA I0100103](https://www.opendata.vip/notes/nutrientContentInfo/I0100103) |
| 肩胛小排（生） | 240 / 17.22 / 19.03 / 0 | 240 / 17.22 / 19.03 / 0 | [FDC 170827](https://fdc.nal.usda.gov/food-details/170827/nutrients) |
| 牛蹄筋（生） | 151 / 34.1 / 0.5 / 2.6 | 151 / 34.1 / 0.5 / 2.6 | [CFCT6 082109](https://foodsect.com/d/1932-zhong-guo-shi-wu-cheng-fen-biao-biao-zhun-ban-di-6-ban-neng-liang-he-shi-wu-yi-ban-ying-yang-cheng-fen) · [中疾控条目 831](https://nlc.chinanutri.cn/fq/foodinfo/831.html) |
| 牛百叶（生） | 57 / 11.7 / 1.3 / 0 | 57 / 11.7 / 1.3 / 0 | [MEXT 11096](https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11096_7) |
| 牛大肠（生） | 150 / 9.3 / 13 / 0 | 150 / 9.3 / 13 / 0 | [MEXT 11099](https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11099_7) |
