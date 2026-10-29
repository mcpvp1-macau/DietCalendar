# v2.1 手机端设计参考

通过 GitHub repository search 和仓库信息调研（2026-10-29），只借鉴信息组织和交互方向，未整段复制应用代码：

- [hermes-mobile-pwa](https://github.com/willscott-v2/hermes-mobile-pwa)，MIT：手机优先 PWA 的紧凑控制界面。
- [paddock](https://github.com/lntvan166/paddock)，MIT：移动端仪表盘与状态信息组织。
- [HabitSync](https://github.com/jofoerster/habitsync)，BSD-3-Clause：习惯目标与进度概览。
- [DoHabit](https://github.com/iNikAnn/DoHabit)，AGPL-3.0：本地优先习惯记录与轻量交互。

图标库比较：Lucide（ISC，少数源自 Feather 的图标另有 MIT）、Tabler Icons（MIT）、Phosphor Core（MIT）和 Material Symbols（Apache-2.0）。四者都可按需使用 SVG；完整仓库 GitHub API size 分别约 28 MB、1.15 GB、6.5 MB、5.17 GB，包含源码与资源，并非最终打包体积。Lucide 线条简洁、与界面一致，选用少量 24px 图标并内联 sprite，实际下载量只包含所用路径；储藏库图形为自绘。仓库大小不是同等构建产物比较。

Lucide 来源：[lucide](https://github.com/lucide-icons/lucide)；许可原文：[LICENSE](https://github.com/lucide-icons/lucide/blob/main/LICENSE)。

ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby granted, provided that the above copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

Plus 图标也适用 Feather MIT License：Copyright (c) 2013-present Cole Bemis. Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to inclusion of this copyright and permission notice in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
