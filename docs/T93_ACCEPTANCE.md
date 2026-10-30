# T93 实测记录

- 测试在隔离的临时数据库和目录运行；未修改真实餐 41/42。模型为容器配置的本机 `qwen3-vl:4b-instruct`。10 张样本直接读取已有展示图（历史数据，不能还原原始像素），不是新原图质量评估。
- 原文件 `food1.jpg` 完整上传 5 次，成功 **0/5**，三次结果全空。日志（秒）：

```text
photo=1 attempt=1 size=1024 q=92 empty items=0 用时=5.7s
photo=1 attempt=2 size=1280 q=92 empty items=0 用时=0.6s
photo=1 attempt=3 size=896 q=95 empty items=0 用时=8.0s
photo=2 attempt=1 size=1024 q=92 empty items=0 用时=2.8s
photo=2 attempt=2 size=1280 q=92 empty items=0 用时=0.6s
photo=2 attempt=3 size=896 q=95 empty items=0 用时=0.6s
photo=3 attempt=1 size=1024 q=92 empty items=0 用时=0.6s
photo=3 attempt=2 size=1280 q=92 empty items=0 用时=0.6s
photo=3 attempt=3 size=896 q=95 empty items=0 用时=0.7s
photo=4 attempt=1 size=1024 q=92 empty items=0 用时=0.6s
photo=4 attempt=2 size=1280 q=92 empty items=0 用时=0.6s
photo=4 attempt=3 size=896 q=95 empty items=0 用时=0.7s
photo=5 attempt=1 size=1024 q=92 empty items=0 用时=0.6s
photo=5 attempt=2 size=1280 q=92 empty items=0 用时=0.7s
photo=5 attempt=3 size=896 q=95 empty items=0 用时=0.7s
```

10 张不同历史照片，命中 **6/10**，未达到 9/10：

| 文件（均在 `data/photos/2026/10/29/`） | 命中档 | items |
|---|---|---:|
| 6a4766040d984054bf0a83030759b274.jpg | 无 | 0 |
| 2dbf01ac4a5c483daec12cc1baa87213.jpg | 1024q92 | 5 |
| e72b37ab45f94a3e80db7ee33c191af0.jpg | 无 | 0 |
| bb03c3cf3d1c417cb5d71d721c3a0d65.jpg | 无 | 0 |
| 425065f1c2c145a4854d3b396fd07455.jpg | 1024q92 | 4 |
| e2d831cb88844b328695c1efda21faa7.jpg | 1024q92 | 1 |
| 46f6d1697a0140d6b0d2457b11b52f5c.jpg | 1024q92 | 6 |
| 0d17edb9fafe4a6ebe9cbb0019613703.jpg | 无 | 0 |
| 269886122356421cb04a774e59b48948.jpg | 1024q92 | 4 |
| 984b5c157eb6406497706d892be77a9e.jpg | 1024q92 | 3 |

同一原文件上传三次的 `_vlm.jpg` MD5：`4d5289e89cc5e7a5471d92a1c425e111`、`4d5289e89cc5e7a5471d92a1c425e111`、`4d5289e89cc5e7a5471d92a1c425e111`。上传前端已取消压缩，因此不再产生浏览器 q70–q95 分档差异。

新上传的四个文件（完整链路实际产物）：

```text
d17a65e4cd9845259701c11467616f56.jpg
d17a65e4cd9845259701c11467616f56_orig.jpg
d17a65e4cd9845259701c11467616f56_t.jpg
d17a65e4cd9845259701c11467616f56_vlm.jpg
view_url=/api/media/2026/10/30/d17a65e4cd9845259701c11467616f56_orig.jpg
```

三张并发任务的后端采样：`[(processing_at 非空, 1 秒), (空, 无秒数), (空, 无秒数)]`，结束后均 `ready, processing_at=NULL`；模型调用用阻塞桩模拟，未在浏览器采样角标。总进度函数模拟序列 `0,13,33,33,48,67,67,80,100`；不是实网采样。

真实餐 41/42 的 8 张展示图、缩略图和 `_orig.jpg` 均存在；数据库只读。浏览器控制服务不可用，无法实际打开、采集大图 src、胶囊 display/尺寸或拖动效果；也未对历史图片首次识别或生成 `_vlm`。历史照片按需从展示图生成 `_vlm`，质量属于历史数据，不自动重识别。

`node --check app/static/app.js` 通过；容器 `pytest -q`：113 passed；进度函数 Node 测试通过。最初隔离实测使用了修复前的删除代码，测试餐删除报错；随后按 ID 从隔离数据库清理，真实数据库未操作。

文档冲突：`UPLOAD_QUEUE_UX.md` 的压缩和首张后跳转与本任务书冲突，已按任务书实现原文件上传、整批完成后跳转。结果目标仍未达到，不应将本次识别稳定性当作验收通过。
