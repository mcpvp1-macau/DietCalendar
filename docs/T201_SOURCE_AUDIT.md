# T201 肉禽原材料来源审计

每 100 g 指去骨后实际吃下的可食部分，含骨条目仅表明购入形态，称重须去除骨头；不含骨髓。鸡架、筒骨等不能直接用整块带骨重量套用本值。带皮条目含皮，去皮条目不含皮；配方与皮脂比例会使估值变化很大。默认份量同样是可食部重量。数据来自 [USDA FoodData Central SR Legacy](https://fdc.nal.usda.gov/download-datasets/)，逐条列出英文原始描述；EST 是近似而非 USDA 对该商品的实测。猪皮、猪蹄筋、鸭鹅分部位等低可靠度估算尤其不宜视为精确值。

猪肋排（生）、梅花肉（生）、五花肉（生）及鸡腿肉带皮/去皮已有记录，避免创建同义重复；鸭胸去皮沿用既有「鸭胸肉（去皮生）」116 kcal。本批新增整只鸡腿的带皮/去皮对分别为 214/120 kcal，而旧「鸡腿肉（带皮生）/（去皮生）」为 162/125，相差 37 kcal，未擅改用户要求保留的旧行；它们未满足此次 40 kcal 差距要求，使用新增整只鸡腿条目可明确区分。猪小排、前排按不同零售切法分别保留，近似值相同并非实测相同。

| 名称 | kcal100 | 来源 | 依据 | 可靠度 |
|---|---:|---|---|---|
| 猪颈肉（生） | 186 | EST | [167849](https://fdc.nal.usda.gov/food-details/167849/nutrients) Pork, fresh, shoulder, (Boston butt), blade (steaks), separable lean and fat, raw；猪颈肉脂肪分布不定，以肩胛梅花肉近似 | 低 |
| 猪颊肉（生） | 655 | EST | [168269](https://fdc.nal.usda.gov/food-details/168269/nutrients) Pork, fresh, variety meats and by-products, jowl, raw；按带脂猪颊肉近似，修脂程度可显著改变数值 | 低 |
| 猪前排（生，带骨） | 277 | EST | [167853](https://fdc.nal.usda.gov/food-details/167853/nutrients) Pork, fresh, spareribs, separable lean and fat, raw；以前肋部可分离瘦肉和脂肪近似 | 低 |
| 猪后排（生，带骨） | 189 | EST | [167895](https://fdc.nal.usda.gov/food-details/167895/nutrients) Pork, fresh, loin, country-style ribs, separable lean and fat, raw；以后腰肋部带脂肉近似 | 低 |
| 猪小排（生，带骨） | 277 | EST | [167853](https://fdc.nal.usda.gov/food-details/167853/nutrients) Pork, fresh, spareribs, separable lean and fat, raw；以猪肋排可分离肉和脂肪近似 | 低 |
| 猪软骨（生） | 212 | EST | [167859](https://fdc.nal.usda.gov/food-details/167859/nutrients) Pork, fresh, variety meats and by-products, feet, raw；以含软骨、皮及筋的猪蹄可食部近似，纯软骨可能不同 | 低 |
| 猪筒骨（生，带骨） | 193 | EST | [168226](https://fdc.nal.usda.gov/food-details/168226/nutrients) Pork, fresh, leg (ham), shank half, separable lean and fat, raw；以猪腿下段可分离肉和脂肪近似，不含骨髓 | 低 |
| 猪肘子（生，带骨） | 193 | EST | [168226](https://fdc.nal.usda.gov/food-details/168226/nutrients) Pork, fresh, leg (ham), shank half, separable lean and fat, raw；以猪腿下段肉及脂肪近似，带皮程度不同会有偏差 | 低 |
| 猪尾巴（生，带骨） | 212 | EST | [167859](https://fdc.nal.usda.gov/food-details/167859/nutrients) Pork, fresh, variety meats and by-products, feet, raw；以富含皮和结缔组织的猪蹄可食部近似 | 低 |
| 猪耳朵（生） | 212 | EST | [167859](https://fdc.nal.usda.gov/food-details/167859/nutrients) Pork, fresh, variety meats and by-products, feet, raw；以富含皮及软骨的猪蹄近似 | 低 |
| 猪舌（生） | 225 | USDA | [168275](https://fdc.nal.usda.gov/food-details/168275/nutrients) Pork, fresh, variety meats and by-products, tongue, raw；直接取同部位生品可食组织 | 较高 |
| 猪皮（生） | 349 | EST | [171452](https://fdc.nal.usda.gov/food-details/171452/nutrients) Chicken, broilers or fryers, skin only, raw；缺少可直接核实的生猪皮，暂以生鸡皮近似，种属与脂肪差异大 | 低 |
| 猪板油（生） | 857 | USDA | [167861](https://fdc.nal.usda.gov/food-details/167861/nutrients) Pork, fresh, variety meats and by-products, leaf fat, raw；直接取同部位生品可食组织 | 较高 |
| 猪肥膘（生） | 857 | EST | [167861](https://fdc.nal.usda.gov/food-details/167861/nutrients) Pork, fresh, variety meats and by-products, leaf fat, raw；以板油近似背膘，皮下组织含量差异大 | 低 |
| 猪瘦肉（生） | 134 | USDA | [168220](https://fdc.nal.usda.gov/food-details/168220/nutrients) Pork, fresh, composite of trimmed retail cuts (leg, loin, shoulder), separable lean only, raw；直接取同部位生品可食组织 | 较高 |
| 猪肉末（瘦，生） | 134 | EST | [168220](https://fdc.nal.usda.gov/food-details/168220/nutrients) Pork, fresh, composite of trimmed retail cuts (leg, loin, shoulder), separable lean only, raw；以可分离瘦猪肉近似瘦肉末；实际肥脂比例不固定 | 低 |
| 猪肉末（肥瘦3:7，生） | 350.9 | EST | [168220](https://fdc.nal.usda.gov/food-details/168220/nutrients) + [167861](https://fdc.nal.usda.gov/food-details/167861/nutrients)；70%可分离瘦猪肉与30%生猪板油按质量加权；板油不等于纯脂肪，混合比例依成品计算 | 低 |
| 猪腱子（生，去骨） | 119 | EST | [168228](https://fdc.nal.usda.gov/food-details/168228/nutrients) Pork, fresh, leg (ham), shank half, separable lean only, raw；以后腿下段可分离瘦肉近似，筋膜含量不定 | 低 |
| 猪蹄筋（生） | 119 | EST | [168228](https://fdc.nal.usda.gov/food-details/168228/nutrients) Pork, fresh, leg (ham), shank half, separable lean only, raw；以后腿下段瘦肉近似，未计单独筋组织组成 | 低 |
| 整鸡（生，带骨） | 215 | USDA | [171447](https://fdc.nal.usda.gov/food-details/171447/nutrients) Chicken, broilers or fryers, meat and skin, raw；直接取同部位生品可食组织 | 较高 |
| 童子鸡（生，带骨） | 200 | EST | [171507](https://fdc.nal.usda.gov/food-details/171507/nutrients) Chicken, cornish game hens, meat and skin, raw；以 Cornish game hen 生肉及皮近似童子鸡，品种差异大 | 低 |
| 鸡胸肉（去皮，生） | 120 | USDA | [171077](https://fdc.nal.usda.gov/food-details/171077/nutrients) Chicken, broiler or fryers, breast, skinless, boneless, meat only, raw；直接取同部位生品可食组织 | 较高 |
| 鸡胸肉（带皮，生） | 172 | USDA | [171474](https://fdc.nal.usda.gov/food-details/171474/nutrients) Chicken, broilers or fryers, breast, meat and skin, raw；直接取同部位生品可食组织 | 较高 |
| 鸡腿（整只，去皮，生，带骨） | 120 | USDA | [173619](https://fdc.nal.usda.gov/food-details/173619/nutrients) Chicken, broilers or fryers, leg, meat only, raw；直接取同部位生品可食组织 | 较高 |
| 鸡腿（整只，带皮，生，带骨） | 214 | USDA | [172378](https://fdc.nal.usda.gov/food-details/172378/nutrients) Chicken, broilers or fryers, leg, meat and skin, raw；直接取同部位生品可食组织 | 较高 |
| 鸡腿排（去皮，生，去骨） | 121 | USDA | [173627](https://fdc.nal.usda.gov/food-details/173627/nutrients) Chicken, broilers or fryers, dark meat, thigh, meat only, raw；直接取同部位生品可食组织 | 较高 |
| 鸡腿排（带皮，生，去骨） | 221 | USDA | [172385](https://fdc.nal.usda.gov/food-details/172385/nutrients) Chicken, broilers or fryers, thigh, meat and skin, raw；直接取同部位生品可食组织 | 较高 |
| 鸡柳（生） | 120 | EST | [171077](https://fdc.nal.usda.gov/food-details/171077/nutrients) Chicken, broiler or fryers, breast, skinless, boneless, meat only, raw；以去皮鸡胸肉近似鸡小胸，非裹粉制品 | 低 |
| 鸡翅尖（生，带骨） | 191 | EST | [172390](https://fdc.nal.usda.gov/food-details/172390/nutrients) Chicken, broilers or fryers, wing, meat and skin, raw；以全翅肉皮近似翅尖可食部，翅尖皮与软骨比例不同 | 低 |
| 鸡架（生，带骨） | 319 | EST | [171469](https://fdc.nal.usda.gov/food-details/171469/nutrients) Chicken, broilers or fryers, back, meat and skin, raw；以鸡背肉皮近似残留鸡架可食部，残肉多少不定 | 低 |
| 鸡皮（生） | 349 | USDA | [171452](https://fdc.nal.usda.gov/food-details/171452/nutrients) Chicken, broilers or fryers, skin only, raw；直接取同部位生品可食组织 | 较高 |
| 鸡脖（生，带骨） | 297 | USDA | [172382](https://fdc.nal.usda.gov/food-details/172382/nutrients) Chicken, broilers or fryers, neck, meat and skin, raw；直接取同部位生品可食组织 | 较高 |
| 鸡血（生） | 75 | EST | 现有猪血（生）；以现有猪血生品估算，禽类血液可能不同 | 低 |
| 乌鸡（生，带骨） | 215 | EST | [171447](https://fdc.nal.usda.gov/food-details/171447/nutrients) Chicken, broilers or fryers, meat and skin, raw；以普通肉鸡肉皮近似，品种及皮脂比例不同 | 低 |
| 老母鸡（生，带骨） | 258 | USDA | [172400](https://fdc.nal.usda.gov/food-details/172400/nutrients) Chicken, stewing, meat and skin, raw；直接取同部位生品可食组织 | 较高 |
| 整鸭（生，带骨） | 404 | USDA | [172408](https://fdc.nal.usda.gov/food-details/172408/nutrients) Duck, domesticated, meat and skin, raw；直接取同部位生品可食组织 | 较高 |
| 鸭胸肉（带皮，生） | 404 | EST | [172408](https://fdc.nal.usda.gov/food-details/172408/nutrients) Duck, domesticated, meat and skin, raw；以家鸭整体肉皮近似鸭胸带皮，实际皮脂比例差异大 | 低 |
| 鸭腿（去皮，生，带骨） | 135 | EST | [172410](https://fdc.nal.usda.gov/food-details/172410/nutrients) Duck, domesticated, meat only, raw；以家鸭整体去皮肉近似腿肉 | 低 |
| 鸭腿（带皮，生，带骨） | 404 | EST | [172408](https://fdc.nal.usda.gov/food-details/172408/nutrients) Duck, domesticated, meat and skin, raw；以家鸭整体肉皮近似腿肉 | 低 |
| 鸭翅中（生，带骨） | 404 | EST | [172408](https://fdc.nal.usda.gov/food-details/172408/nutrients) Duck, domesticated, meat and skin, raw；以家鸭整体肉皮近似翅中可食部 | 低 |
| 鸭胗（生） | 94 | EST | [171456](https://fdc.nal.usda.gov/food-details/171456/nutrients) Chicken, gizzard, all classes, raw；以生鸡胗近似鸭胗，种属差异未测量 | 低 |
| 鹅胸肉（去皮，生） | 161 | EST | [172413](https://fdc.nal.usda.gov/food-details/172413/nutrients) Goose, domesticated, meat only, raw；以家鹅整体去皮肉近似鹅胸肉 | 低 |
| 鹅胸肉（带皮，生） | 371 | EST | [174470](https://fdc.nal.usda.gov/food-details/174470/nutrients) Goose, domesticated, meat and skin, raw；以家鹅整体肉皮近似鹅胸带皮 | 低 |

## T200 六条回查

| 名称 | 原值 | USDA 对应条目 | 处理 |
|---|---:|---|---|
| 鸭腿（生） | 404 | [172408](https://fdc.nal.usda.gov/food-details/172408/nutrients) 家鸭生肉和皮 404；SR Legacy 未见生鸭腿分部位记录 | 保留 EST；非腿实测 |
| 鸭翅（生） | 404 | [172408](https://fdc.nal.usda.gov/food-details/172408/nutrients) 家鸭生肉和皮 404；未见生鸭翅分部位记录 | 保留 EST；非翅实测 |
| 羊排（生） | 342 | [174377](https://fdc.nal.usda.gov/food-details/174377/nutrients) 羊肋排生瘦肉及脂肪 342 | 不修正 |
| 羊蝎子（生） | 342 | [174377](https://fdc.nal.usda.gov/food-details/174377/nutrients) 羊肋排生瘦肉及脂肪 342；非脊骨 | 保留 EST；非脊骨实测 |
| 鸡翅中（生） | 191 | [172390](https://fdc.nal.usda.gov/food-details/172390/nutrients) 生鸡全翅肉皮 191 | 保留 EST；非翅中实测 |
| 鸡翅根（生） | 191 | [172390](https://fdc.nal.usda.gov/food-details/172390/nutrients) 生鸡全翅肉皮 191 | 保留 EST；非翅根实测 |

SR Legacy 没有查到相应生品细分记录；相同的估算值不构成各部位实测值相同的证据。原值并未冒充细分实测，没有依据对其做无证据数值修正。
