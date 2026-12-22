# T229 · 饮食日历界面研究

手机上最常见的两个问题是“哪天记过”和“这一餐吃了多少”。前者需要横向扫视整周，后者需要在同一列比较数字。两者都怕重复的卡框抢走注意力。

## 可复核的案例

以下尺寸只引用规范或源码中明确的数值。产品帮助页用于判断信息顺序和视觉关系。主色指持续用于操作和选中的颜色，不计图表和状态色。

| 案例与资料 | 具体做法 | 在这里的用途 |
| --- | --- | --- |
| [Linear 界面更新](https://linear.app/changelog/2026-03-12-ui-refresh) | 降低侧栏亮度，统一页头和视图控制的位置，重新校准图标尺寸。 | 导航用中性底色，当前项才上色。 |
| [Raycast 图标改版](https://www.raycast.com/blog/a-fresh-look-and-feel) | 把不同隐喻的图标放进同一套绘制规则，统一视觉重量。 | 新增入口沿用底栏的线性图标语言，图标小于点击区。 |
| [Vercel Geist](https://vercel.com/geist/colors) | 区分两层背景，中性灰承担文字、图标和分隔线，色阶 4–6 表示边界强度。 | 内容组用弱线，输入框用较强边界，常驻区域不用投影。 |
| [GitHub Primer](https://primer.style/product/css-utilities/typography/) | 手机端字号依次有 12、14、16、18、22、26、32 px，行高分 1.25 和 1.5。 | 单位与读数分级，标题缩短行高。 |
| [Supabase Studio](https://supabase.com/design-system/docs/color-usage) | 用 app 底色和 surface 100/200/300 区分深度，面板与弹窗有不同的表面规则。 | 保留页面、内容和重点数据三个层次，暗色逐层调亮。 |
| [Cal.com 日期组件源码](https://github.com/calcom/cal.diy/blob/main/packages/features/calendars/components/DatePicker.tsx) | 七列网格间隔 gap-1，星期 text-xs、日期 text-sm，普通日期 rounded-md，单一品牌色实底和 5 px 圆点表达不同状态。 | 日期位置固定，记录标记与今天分开。 |
| [Actual Budget 预算表](https://actualbudget.org/docs/tour/budget/) | 月标题下并排预算、支出、结余三列，类别组下连续排列明细，共享列线和表头。 | 摄入、消耗、还能吃同排，六项统计共享一个表面。 |
| [Thufir 自托管 Things 风格 PWA](https://github.com/fazalmajid/Thufir/blob/main/src/lib/components/task/TaskItem.svelte) | 行内 gap-3、上下 py-2，常态无阴影，悬停才铺灰底，编辑框用蓝边，辅助字段 text-xs。 | 储藏库采用固定缩略图列、伸缩名称列和独立操作列。 |
| [Cronometer 能量摘要](https://support.cronometer.com/hc/en-us/articles/30300963266452-Mobile-Energy-Summary) | 日记顶部并置摄入、消耗与目标余额，环图分色，读数保留文字标签。 | 总量先读，三种营养素用环和图例补充。 |
| [MyFitnessPal Today](https://support.myfitnesspal.com/hc/en-us/articles/39985611667341-Your-Today-tab) | 顶部先给已摄入和剩余热量，再给宏量营养明细，餐次在下方连续排列。 | 热量字号大于条目名称，条目下再列克数。 |
| [Fantastical iOS](https://flexibits.com/fantastical-ios/help/calendar-views) | 月历在日期下用彩点表示事件，密度热图留给年视图。 | 每天只用小点表示记录，照片有独立位置，不给整格染状态色。 |
| [iOS 文件](https://support.apple.com/guide/iphone/modify-files-and-folders-iphc61044c11/27/ios/27) | 浏览视图可在图标与列表间切换，列表用缩略图和名称定位同一文件。 | 库存以名称为主，照片和份量沿固定边线对齐。 |

## 五项落地决定

1. **表面与颜色**。浅灰纸底、白色数据面、深墨蓝日摘要。钴蓝只标记操作和当前项，墨蓝负责强调。达标用绿、警告用赭、超标或失败用红。保留手动主题和 prefers-color-scheme，暗色使用独立底色、线色和前景色。
2. **排印和留白**。系统字体配 tabular-nums。辅助文字 12–13、正文 15–16、组标题 18、页标题 26、主读数约 28 px。标题行高 1.25，正文 1.5。间距以 4 px 为基数，组内 8–12，组间 24。
3. **月历**。七列共享白底，横线分周，今天用实心圆，记录用色点和热量，照片放在日期与热量之间。六周月份和窄屏保留缩略图。
4. **摘要与列表**。日摘要整块反白，餐详情放大总量。餐次、库存、设置、统计图之间用细线与留白，取消常驻阴影。输入框和缩略图用 4–8 px 圆角。
5. **操作和空状态**。底部加号收回导航栏，保留触控面积。入口和空状态用本地单色线图，配原有标题和操作。只用静态选中与按下色，弹层无动效。

对照截图采用独立样例库，示例缩略图取自 [Unsplash](https://unsplash.com/)（[蔬菜](https://images.unsplash.com/photo-1512621776951-a57141f2eefd)、[鱼](https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2)、[早餐](https://images.unsplash.com/photo-1511690743698-d9d85f2fbf38)、[水果](https://images.unsplash.com/photo-1493770348161-369560ae357d)、[餐盘](https://images.unsplash.com/photo-1476224203421-9ac39bcb3327)）。应用自身无需联网获取图片或字体。

## 同一示例库的 390 × 844 对照

| 页面 | 改前 | 改后 |
| --- | --- | --- |
| 月历 | ![改前月历](images/t229/before-calendar.png) | ![改后月历](images/t229/after-calendar.png) |
| 当天 | ![改前当天](images/t229/before-day.png) | ![改后当天](images/t229/after-day.png) |
| 餐食 | ![改前餐食](images/t229/before-meal.png) | ![改后餐食](images/t229/after-meal.png) |
| 储藏库 | ![改前储藏库](images/t229/before-pantry.png) | ![改后储藏库](images/t229/after-pantry.png) |
| 统计 | ![改前统计](images/t229/before-stats.png) | ![改后统计](images/t229/after-stats.png) |
| 设置 | ![改前设置](images/t229/before-settings.png) | ![改后设置](images/t229/after-settings.png) |
