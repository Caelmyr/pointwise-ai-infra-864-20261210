# 减振试验台复核

## 本机运行

Python 3.11 直接在项目根目录运行：

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
PYTHONPATH=src python3 -m vibe_review --db :memory: demo
PYTHONPATH=src python3 -m vibe_review --db :memory: walkthrough --out docs/walkthrough-result.json
PYTHONPATH=src python3 -m vibe_review fault-replay --count 511 --trials 9
PYTHONPATH=src python3 -m vibe_review bench --count 1024
```

演示登记装夹、启用模型、导入脉冲，生成审核结论，完成一次单件复测回件并读取台账变更。

`walkthrough` 一次性落地驱动对照与追加测量策略：用 `burst-cycle.csv` 验证实际驱动 14/24 时旧试样关系仍成立（`drive-shift`、可放行），交换两条驱动脉冲身份后配对失败且证据范围缩小（`inconclusive`、不可放行），驱动回到 10/20 时才判定试样超差；再对单条有效新世代试样＋旧世代驱动＋零权重的录制演示证据不足、领取唯一 `sweep` 机时并按匹配范围回件，以及换装到新世代后旧工单回件只作用于原归属。机时占用、工单与台账均持久化，重启或重试不重复消费。

## 试验台录制

`--db` 选用同一状态文件。`review-csv bench-4 3 sample_data/burst-cycle.csv` 读取已登记装夹的窗口；`contrast-csv bench-4 3 sample_data/burst-cycle.csv` 输出两路配对、命令/驱动双残差与放行结论。`request /routes` 枚举包括录制入档、标定、复核、驱动对照和工单在内的接口。字段及运行次序见 `docs/SPEC.md`，数据职责见 `docs/DESIGN.md`，策略在示例上的业务结果见 `docs/walkthrough-result.json`。

## 可选容器启动

`docker compose up -d --build` 后 18592 提供 HTTP 业务入口及 `/healthz`。状态保存在 `bench-data`。结束可执行 `docker compose down`。
