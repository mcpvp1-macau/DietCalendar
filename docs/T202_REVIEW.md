# T202 前两批数值复核

每百克为去骨可食部分，非带骨整重；热量单位 kcal。对 SR Legacy 下载数据按部位和生熟检索；“未见”仅指该数据集，不能证明 USDA 其他数据集完全没有。EST 的混合比例是明确的工作假设，不是实测部位比例，不应视为精确值。

| 名称 | 原值 | USDA 条目（链接） | 判定 | 理由 |
|---|---:|---|---|---|
| 整鸡（生，带骨） | 215 | [171447 生肉鸡肉及皮](https://fdc.nal.usda.gov/food-details/171447/nutrients) | 保留 215 USDA | USDA 全鸡肉皮，去骨后可食部，直接对应。 |
| 乌鸡（生，带骨） | 215 | [171447 生肉鸡肉及皮](https://fdc.nal.usda.gov/food-details/171447/nutrients) | 改为 111 EST | 无乌鸡独立记录；[乌骨鸡成分](https://www.hpcn21.com/shiwuku/wuguji) 111 kcal、蛋白22.3、脂肪2.3、碳水0.3；其生熟及皮比例未明确，故仅低可靠度估算。 |
| 整鸭（生，带骨） | 404 | [172408 家鸭生肉皮](https://fdc.nal.usda.gov/food-details/172408/nutrients) | 保留 404 USDA | USDA 全鸭肉及皮可食部。 |
| 鸭胸肉（带皮，生） | 404 | [172408](https://fdc.nal.usda.gov/food-details/172408/nutrients)、[172410 家鸭生肉](https://fdc.nal.usda.gov/food-details/172410/nutrients) | 改为 197.82 EST | 缺生家鸭带皮胸独立记录；假设 75%全鸭去皮肉与25%全鸭肉皮混合，逐项质量加权后按4/9/4算热量，皮脂比例仅为低可靠度假设。 |
| 鸭腿（带皮，生，带骨） | 404 | [172408](https://fdc.nal.usda.gov/food-details/172408/nutrients)、[172410](https://fdc.nal.usda.gov/food-details/172410/nutrients) | 改为 265.29 EST | 无独立生鸭腿记录；两种全鸭可食部各50%质量加权，4/9/4反算；比例假设，可靠度低。 |
| 鸭翅中（生，带骨） | 404 | [172408](https://fdc.nal.usda.gov/food-details/172408/nutrients)、[172410](https://fdc.nal.usda.gov/food-details/172410/nutrients) | 改为 292.18 EST | 无独立生鸭翅中记录；全鸭肉皮60%及全鸭去皮肉40%质量加权，4/9/4反算；比例假设，可靠度低。 |
| 猪腱子（生，去骨） | 119 | [168228 猪后腿下段生瘦肉](https://fdc.nal.usda.gov/food-details/168228/nutrients) | 保留 119 EST | 生猪腿下段瘦肉近似腱子，筋膜含量未量化，可靠度低。 |
| 猪蹄筋（生） | 119 | [168228 猪腿下段生瘦肉](https://fdc.nal.usda.gov/food-details/168228/nutrients) | 改为 126 EST | 无生猪蹄筋独立记录；以[鲜水牛筋商品数据](https://www.malukaglobal.com/pdf/buffalo-offals.pdf)蛋白18、脂肪6为跨种近似，碳水假设0，4/9/4为126；原料品种、水分及数据质量不确定，可靠度低。肌腱富含胶原蛋白，并非缺乏蛋白质。 |
| 鸡胸肉（去皮，生） | 120 | [171077 生去皮去骨胸肉](https://fdc.nal.usda.gov/food-details/171077/nutrients) | 保留 120 USDA | 蛋白22.5、脂肪2.62；同部位。 |
| 鸡腿（整只，去皮，生，带骨） | 120 | [173619 生鸡腿纯肉](https://fdc.nal.usda.gov/food-details/173619/nutrients) | 保留 120 USDA | 蛋白19.16、脂肪4.22；独立记录，和鸡胸只是整数热量碰巧相同。 |
| 鸡柳（生） | 120 | [171077 生去皮鸡胸](https://fdc.nal.usda.gov/food-details/171077/nutrients) | 保留 120 EST | 未见生鸡小胸独立记录；鸡胸近似，非小胸实测，可靠度低。 |

同为 T200 的鸭腿（生）、鸭翅（生）分别由 404 更新为 265.29、292.18 EST，使用上表相应腿、翅假设，避免同一生带皮形态出现冲突。所有假设系数仅用于估算，不能解释为皮肤真实占比。
