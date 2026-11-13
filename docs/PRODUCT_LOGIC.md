# DietCalendar 产品逻辑图

本文描述仓库代码中的餐食流程；函数名是规则出处。
`app/routers/meals.py`、`app/services/nutrition.py` 和 `app/static/app.js` 有并行修改，以下是本次读取到的工作区逻辑，不代表已部署版本。
历史设计文件可能与现行代码不同，行为以代码为准。

## 1. 总览：从用户操作到落库

```text
用户操作
  |
  +-- 拍照/选图 --> 照片上传 --> meal_photos / 图片文件
  |                               |
  |                  recognize --> vision 模型解析食物、克数、做法
  |                  archive ----> 仅存档，不产生识别条目
  |                               |
  |                          match_food
  |                               |
  +-- 语音 ------> Whisper 转文字 --> 文本解析、纠错、储藏库意图
  |                               |
  |               指定储藏库 --> pantry 查找
  |               其他/未找到 --> match_voice_food --> match_food
  |                               |
  +-- 手动 ------> 选择 foods / pantry 或填写固定营养
                                  |
                 +----------------+----------------+
                 | 匹配食物库/储藏库 | 未命中：分类粗估 |
                 +----------------+----------------+
                                  |
                   克数换算、油模式、餐次汇总
                                  |
                       meals + items 落 SQLite
                                  |
                       API 返回 --> 餐食详情/日历
```

- 照片通过 `batch_meal` 建餐、保存照片并异步执行 `_process_photo`；只存档的照片不识别。出处：`app/routers/meals.py:batch_meal`、`_process_photo`。
- 照片识别通过 `vision.estimate` 和 `nutrition.compute_items`，再逐条 `_insert_item` 并 `_recalculate`。出处：`app/routers/meals.py:_process_photo`。
- 语音调用本地转写接口，经过 `voice.parse` 和 `match_voice_food`；用户指定储藏库时先查 pantry，失败后继续查食物库并返回警告。出处：`app/routers/meals.py:voice_meal`、`app/services/voice_meal.py:parse`。
- 手动选择已知食物可以直接使用 ID；手填营养不必经过名称匹配。详情内编辑由整餐 PATCH 保存。出处：`app/routers/meals.py:quick_meal`、`patch_meal`；`app/static/app.js:chooseFood`、`chooseMealPantry`。
- 建餐入口和数据准备不同，最终都将餐与条目写入 SQLite；前端按 API 返回数据展示。出处：`app/routers/meals.py:quick_meal`、`voice_meal`、`_process_photo`、`_meal_dict`。

## 2. 食物匹配决策树

这里的“四级”把精确名称和剥前缀合并为第一级；代码还在子串和模糊比例之间插入最长连续公共片段。出处：`app/services/nutrition.py:match_food`。

```text
名称规范化；为空 --> 无匹配，分数 0
       |
  1. 原名或剥前缀后精确匹配名称/别名？--是--> 1.0
       | 否
  2. 食物名称是输入子串且形态相同？------是--> 0.7
       | 否
  3. 最长连续公共片段达到条件且形态相同？-是--> 0.55
       | 否
  4. SequenceMatcher 比例 >= 0.72？-------是--> 比例 x 0.85
       | 否
  无匹配 --> 调用方选择粗估
```

- 预处理：NFKC、小写、去括号说明、空格及标点符号；空名直接返回 `none`。出处：`app/services/nutrition.py:normalize_name`、`match_food`。
- 第 1 级：仅查 `retired=0` 的 foods；比较标准名称、aliases 表和 `foods.alias` 的 `|` 分隔别名，先把输入前缀中的去皮、带皮、全脂、脱脂、生、熟、卤、煮、蒸剥离，并将原名和剥离名同时参与匹配。命中分数均为 1.0，返回所选 food 行、`name` 或 `alias` 及生熟状态；失败进入第 2 级。出处：`app/services/nutrition.py:match_food`。
- 同级多个候选依次按原始名称完全相同、请求的皮/脂标记、请求生熟状态、ID 排序；未指定状态时偏向熟、未知、生。出处：`app/services/nutrition.py:match_food` 内的 `rank`。
- 第 2 级：去掉“一份、大份、小份、半份、的、了”后，食物标准名至少 2 字且包含在输入中，食物形态集合相同；选择最长名称，分数 0.7，返回对应行；失败进入第 3 级。出处：`app/services/nutrition.py:match_food`、`_food_forms`。
- 第 3 级：标准名与输入的最长连续公共片段至少 3 字、长度至少为输入一半，且形态集合相同；取片段最长者，分数 0.55，返回对应行；失败进入第 4 级。出处：`app/services/nutrition.py:match_food`。
- 第 4 级：对名称和 `foods.alias` 计算相似度，取最高比例；比例至少 0.72 才命中，得分为比例乘 0.85；否则返回无匹配、0 分。此级不查 aliases 表。出处：`app/services/nutrition.py:match_food`。
- 命中后照片计算直接使用所返回行的每百克营养值；未命中时 `compute_items` 调用 `rough.estimate`。出处：`app/services/nutrition.py:compute_items`。
- 语音还有纠错、同义词及分数修正，只有最终分数至少 0.75 才按食物库写入；否则粗估，因此照片与语音接受门槛不同。出处：`app/services/food_aliases.py:match_voice_food`；`app/routers/meals.py:voice_meal`。

## 3. 两条营养计算路径

### 3.1 匹配 food / pantry

令 `g` 为克数，四项都取相应行的每百克值。出处：`app/services/nutrition.py:compute_items`；`app/routers/meals.py:quick_meal`、`_write_items`。

```text
热量 kcal = kcal100    x g / 100
蛋白 g    = protein100 x g / 100
脂肪 g    = fat100     x g / 100
碳水 g    = carb100    x g / 100
```

- 照片初算的热量取最近 5 kcal，正负中点远离零；三大营养素取 1 位小数。`quick_meal` 和整餐写入按乘法保存，未见同样的统一取整。出处：`app/services/nutrition.py:round5`、`compute_items`；`app/routers/meals.py:quick_meal`、`_write_items`。
- 对匹配库行的四项，做法不会直接乘加工系数；做法可影响独立的烹调油计算。出处：`app/services/nutrition.py:compute_items`、`derive_oil`。

### 3.2 粗估：17 类基准

每行依次是每 100 g 的 kcal、蛋白 g、脂肪 g、碳水 g。出处：`app/services/rough.py:_VALUES`。

```text
凉菜        80    4    4     7
面食带料   250    9   11    26
浓酱汁菜   170    9   10     8
主食       150    4    3    28
禽肉       190   20   11     1
畜肉       250   20   17     2
水产       130   18    5     1
蛋类       150   13   10     1
乳制品     100  3.5    4   4.5
豆制品     140   13    7     4
蔬菜        40  2.5  1.5     5
水果        55  0.5  0.3    13
汤粥        45    2  1.5     6
油炸       320   14   20    23
甜点       380    5   18    50
饮品        45    1    1     8
混合菜品   180    8   10    15
```

分类使用名称按正则规则从上往下取第一个命中，顺序如下；一个名称命中多项时不会继续往下。出处：`app/services/rough.py:_RULES`、`classify`。

```text
 1 面食带料：煎饼、馅饼、卷饼、披萨、汉堡、三明治、鸡肉卷
 2 油炸：炸、薯条、天妇罗、油条、酥
 3 凉菜：凉拌、蒜泥、拍黄瓜、拌
 4 浓酱汁菜：咖喱（不接“酱”）、红烧、糖醋（不接“汁”）、干锅、麻辣、卤、酱爆
 5 甜点：蛋糕、面包、饼干、甜点、冰淇淋、月饼、布丁
 6 汤粥：汤、粥、羹、砂锅
 7 主食：饭、面、粉、线、馒头、包子、饺子、饼、馄饨、烧麦、寿司
 8 禽肉：鸡、鸭、鹅、翅、腿、胸
 9 畜肉：牛、猪、羊、肉、排骨、培根、火腿、香肠
10 水产：鱼、虾、蟹、贝、鱿鱼、蛤、生蚝
11 蛋类：蛋
12 乳制品：奶、酸奶、芝士、奶酪、乳
13 豆制品：豆腐、豆干、腐竹、豆浆、豆皮、毛豆
14 蔬菜：菜、蔬、菠菜、生菜、西兰花、蘑菇、菇、菌、瓜、茄、椒、甘蓝等
15 水果：果、莓、橙、苹果、香蕉、葡萄、梨等；柠檬水排除柠檬匹配
16 饮品：茶、咖啡、可乐、汁、奶茶、啤酒、酒、汽水、酸奶饮
17 无上述命中：混合菜品
```

- 做法系数：蒸、煮、生、其他为 1；炒 1.15；煎 1.3；炸 1.7；烤 1.15；未知为 1。出处：`app/services/rough.py:METHOD_FACTORS`。
- 类别为油炸、甜点、饮品或汤粥时强制 1；否则炒且名称含饭/面/粉时为 1.05。出处：`app/services/rough.py:per100`。
- 首次 `estimate`：热量 = 基准热量 × 系数 × g / 100，取最近 5；脂肪 = 基准脂肪 × 系数 × g / 100；蛋白和碳水各为基准 × g / 100；后三项取 1 位小数。出处：`app/services/rough.py:estimate`。
- `per100` 返回的四个基准均乘系数；保存或重读后重新按每百克联动时，可能与首次 `estimate` 的蛋白、碳水不同。出处：`app/services/rough.py:per100`、`estimate`；`app/routers/meals.py:_write_items`、`_meal_items`。
- 粗估可额外记录唯一的种子库名称匹配；这不改变首次 `estimate` 的粗估计算，后续保存/联动的基准见第 6 节。出处：`app/services/rough.py:match_seed`、`estimate`；`app/routers/meals.py:_write_items`。

## 4. 自动加油判定

```text
derive_oil(items, oil_mode)
  |
  +-- manual --> 原条目原样返回；不推导
  +-- off ----> 去除 is_oil 条目；不推导
  +-- 非 auto/manual/off --> 抛错
  +-- auto --> 先排除原 is_oil
                |
                +-- 剩余非空且全部 no_auto_oil --> 无新油
                |
                +-- 计算合格条目：非粗估、非 no_auto_oil
                      炒或煎克数之和 S；炸克数之和 F
                      油克数 = min(S x 0.08, 20) + min(F x 0.15, 30)
                         |
                         +-- <= 0 --> 无新油
                         +-- > 0 --> 取 foods 中“花生油”加一行
```

- 没有合格的炒/煎/炸，或合格克数合计为零时不生成油；粗估条目不参与，蒸、煮、烤、生、其他不参与。出处：`app/services/nutrition.py:derive_oil`。
- 新油名为“烹调油(假设)”，使用花生油每百克营养换算；热量取 5 的倍数，蛋白、脂肪、碳水取 1 位小数。找不到花生油时抛错。出处：`app/services/nutrition.py:derive_oil`。
- 语音只有转写文字中明确出现的有效做法才保留；否则为“其他”并在该次写入标记 `no_auto_oil`。该标记未见写入 items 字段，后续重算不能假定它持久存在。出处：`app/routers/meals.py:voice_meal`、`_write_items`、`_recalculate`。
- 自动重算先删来源照片为空的油条目，再由现存条目派生；手动模式保留用户油，关闭模式不推导。出处：`app/routers/meals.py:_recalculate`；`app/services/nutrition.py:derive_oil`。
- 整餐 PATCH 若提交油条目会将模式设为 manual；删除油条目前端提交 off；恢复自动由前端提交 auto。出处：`app/routers/meals.py:patch_meal`；`app/static/app.js` 的 `data-remove`、`oil-auto` 处理。
- 快速手动建餐直接插入条目并求和，未调用上述派生函数。出处：`app/routers/meals.py:quick_meal`。

## 5. 不确定区间

| 计算位置 | 条件 | 下界 | 上界 |
|---|---|---:|---:|
| `compute_items` | 任一粗估 | 总热量 × 0.70 | 总热量 × 1.35 |
| `compute_items` | 无粗估，且无低置信 | 总热量 × 0.85 | 总热量 × 1.15 |
| `compute_items` | 无粗估，任一 confidence < 0.5 | 总热量 × 0.85 × 0.9 | 总热量 × 1.15 × 1.1 |
| `_recalculate`、整餐 PATCH、详情显示 | 有粗估 | 总热量 × 0.70 | 总热量 × 1.35 |
| `_recalculate`、整餐 PATCH、详情显示 | 无粗估 | 总热量 × 0.85 | 总热量 × 1.15 |

- `compute_items` 的无粗估结果使用 `round5`；粗估区间不做该取整。出处：`app/services/nutrition.py:compute_items`。
- 照片落库后的 `_recalculate`、PATCH 和详情显示没有额外的低置信乘数；不要把首次计算值当作最终持久化区间。出处：`app/routers/meals.py:_process_photo`、`_recalculate`、`patch_meal`；`app/static/app.js:renderMeal`、`updateMealTotals`。
- `quick_meal` 使用 0.85/1.15；详情展示时热量数字经前端 `kcal` 四舍五入。出处：`app/routers/meals.py:quick_meal`；`app/static/app.js:kcal`。

## 6. 克数联动与每百克基准

```text
每项优先：override_per100（若有）
   否则 1. food_id 对应 foods 行
   否则 2. pantry 对应行（包括旧名称前缀解析）
   否则 3. rough=1 且 rough_match_food_id 对应 foods 行
   否则 4. 保存的 rough_per100 类别基准
   --> per100 x grams / 100
```

- 上述顺序是 `_meal_items` 对每个营养字段分别 `COALESCE` 的顺序；不是粗估匹配 ID 一定存在。出处：`app/routers/meals.py:_meal_items`。
- `_meal_dict` 在 `food_id`、解析出的 `pantry_id` 或 `rough` 存在时返回 `hasPer100=true`；纯手填条目为 false。出处：`app/routers/meals.py:_meal_dict`。
- 前端 `itemValues` 在 hasPer100 且有 per100 时按克数换算；没有 per100 但有基准克数时按比例缩放；hasPer100=false 保持原营养值。出处：`app/static/app.js:normalizeItem`、`itemValues`。
- 纯手填修改克数不联动营养，并显示提示；修改有来源条目的营养可生成覆盖基准，每百克覆盖值 = 输入营养 × 100 / 当前克数。出处：`app/static/app.js` 的 `data-grams` 和 `item-form` 处理。
- 粗估基准在原条目已有 `rough_per100` 时沿用；重算时若名称唯一匹配种子行则以种子值优先。出处：`app/routers/meals.py:_write_items`；`app/services/rough.py:match_seed`。

## 7. 状态与徽章

徽章按以下顺序判断，先命中即返回，单条最多显示一个。出处：`app/static/app.js:itemBadges`。

```text
1 is_oil 且餐油模式 manual --> “手动”：油量手动
2 rough 且非 manual       --> “粗估”：可附分类及种子匹配名
3 hasPer100=false 且非粗估 --> “手动”：固定手填营养
4 user_edited 且有 per100 --> “已改”：有基准的条目被编辑
5 matched 且 confidence < 0.7 --> “低置信”
否则不显示徽章
```

- 低置信徽章阈值是 0.7，与 `compute_items` 扩大区间使用的 0.5 不同。出处：`app/static/app.js:itemBadges`；`app/services/nutrition.py:compute_items`。
- 餐状态可为 pending、ready、failed、confirmed；照片另有 pending、ready、failed、skipped。出处：`app/db.py:SCHEMA`、`init_db`。

## 8. 编辑与保存

- 新建餐选食物或储藏库行走 `POST /api/meals/quick`；已有餐内选食物、选储藏库或手填新增，则更新本地列表并调用 `commitItems`。出处：`app/static/app.js:chooseFood`、`chooseMealPantry`、`mealCustom` 表单处理。
- 删除条目：从本地列表移除并立即 `commitItems('remove')`；删除油还传 off。出处：`app/static/app.js` 的 `data-remove` 处理。
- 改克数：先在前端算显示值，再经 500 ms 定时 `saveMethod`；改油克数传 manual。出处：`app/static/app.js` 的 `data-grams` 处理。
- 替换食物：保留原克数、做法和照片来源，选择后立即 `commitItems`；有食物库营养基准。出处：`app/static/app.js:chooseFood`、`chooseMealPantry`。
- 改做法：ready/confirmed 才允许，更新本地值后经 400 ms 定时 `saveMethod`。出处：`app/static/app.js` 的 `data-method` 处理。
- 编辑条目表单：可改名称、克数和四项营养；有基准且营养改变时写 per100 覆盖值，然后 `commitItems`。出处：`app/static/app.js` 的 `item-form` 处理。
- `commitItems` 和 `saveMethod` 都 PATCH `/api/meals/{id}`，提交整个条目列表；后端 `_write_items` 重建 items 并重新计算餐次汇总。出处：`app/static/app.js:commitItems`、`saveMethod`；`app/routers/meals.py:patch_meal`、`_write_items`。
- 保存按钮条件是 `savedThisVisit || !(touched || dirty)`：条件为真时显示“已保存”且禁用；否则显示“保存”。按钮成功提交后标记 savedThisVisit 并返回当天。出处：`app/static/app.js:renderMeal`、`updateMealTotals`、`save-meal` 处理。
- 定时保存成功可清除 dirty，但 touched 保留，因此用户改过后仍可点击底部保存。出处：`app/static/app.js:saveMethod`、`commitItems`、`updateMealTotals`。
- 在应用内从餐页切走时，若 dirty 则先 `commitItems('leave')`；代码中未见浏览器关闭时保证补写的明确处理。出处：`app/static/app.js:setPage`。
- 保存失败保留 dirty，并显示可重试通知；请求进行中有编辑版本检查。出处：`app/static/app.js:commitItems`、`saveMethod`。

## 9. 通知

- `renderNotice` 先关闭旧结果条，再创建新条；同一时间显示一个结果通知通道。出处：`app/static/app.js:renderNotice`、`closeResult`。
- 非常驻通知 4 秒关闭；带重试动作的 `showNotice` 常驻。出处：`app/static/app.js:renderNotice`、`showNotice`。
- 识别失败结果为常驻，且可存到 localStorage；识别成功结果不常驻。常驻仍可被新通知替换，不能理解成永不消失。出处：`app/static/app.js:showResult`、`renderNotice`。

## 10. 数据落库及表关系

```text
meals (id)
  |-- items.meal_id ------------------> meals.id       外键 ON DELETE CASCADE
  |     |-- food_id ------------------> foods.id       可空外键，默认删除动作
  |     |-- source_photo_id ----------> meal_photos.id 可空外键 ON DELETE SET NULL
  |     |-- pantry_id / 名称前缀 -----> pantry.id      见下方兼容说明
  |     `-- rough_match_food_id ------> foods.id       逻辑引用，未声明外键
  |
  `-- meal_photos.meal_id ------------> meals.id       非空外键 ON DELETE CASCADE

aliases.food_id ----------------------> foods.id       外键 ON DELETE CASCADE
pantry_photos.pantry_id --------------> pantry.id      外键 ON DELETE CASCADE
```

- foods 和 pantry 保存每百克营养；items 保存餐次条目的克数、四项营养、标志及粗估/覆盖基准；meals 保存总热量、区间、蛋白和油模式。出处：`app/db.py:SCHEMA`、`init_db`。
- 此仓库建表和迁移中未见为 items 创建 `pantry_id` 的语句；读取时检测该列是否存在，并兼容 `name_raw` 内 `__pantry__:id:` 编码。不能把它断言为已声明 SQLite 外键。出处：`app/db.py:SCHEMA`、`init_db`；`app/routers/meals.py:_meal_items`、`_write_items`。
- `rough_match_food_id` 在 schema / 迁移中为普通 INTEGER，未声明 REFERENCES；查询时按 rough 条件左连接 foods。出处：`app/db.py:SCHEMA`、`init_db`；`app/routers/meals.py:_meal_items`。
- `db.connect` 开启 SQLite 外键；餐的常规删除使用软删除，不等同于执行 SQL 的物理级联删除。出处：`app/db.py:connect`；`app/routers/meals.py:delete_meal`。
- 照片文件保存在数据目录，数据库记录文件键；运行时数据目录由配置决定。出处：`app/services/storage.py`；`app/db.py:_db_path`。

## 11. 已知设计取舍与可证实的边界

- 餐内自定义食物走固定手填条目并随该餐保存；该提交分支未写入 pantry。出处：`app/static/app.js` 的 `mealCustom` 表单处理；`app/routers/meals.py:quick_meal`、`_write_items`。
- 餐食计算与编辑界面使用热量、蛋白、脂肪、碳水四项；但 foods、pantry、items 的数据库结构含纤维字段，不能概括为数据库完全不存纤维。出处：`app/db.py:SCHEMA`、`init_db`；`app/static/app.js:itemValues`、`item-form`。
- 粗估采用固定类别基准与系数，不是逐菜实测；实际代码没有保证精度的处理。出处：`app/services/rough.py:_VALUES`、`per100`、`estimate`。
- 多图识别结果同名时提示可能重复，由用户自行删除，未见按名称自动合并。出处：`app/routers/meals.py:_meal_dict`；`app/static/app.js:renderMeal`。
- 删除餐次使用软删除；图片随应用数据保留，存储清理由维护脚本负责。出处：`app/routers/meals.py:delete_meal`；`docs/DECISIONS.md`。
- 是否曾明确拍板不做 CSV 导出、体重预测或不录入纤维：代码本身不能证明决策经过；仓库现有历史文档中还有 CSV 的旧规划，代码中未见明确处理，不能将旧规划当作现行功能或确认用户决策。出处：`docs/PLAN.md`；`app/routers/stats.py`、`app/routers/expenditure.py`、`app/main.py`。
