# 减振试验台复核

## 本机运行

Python 3.11 直接在项目根目录运行：

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
PYTHONPATH=src python3 -m vibe_review --db :memory: demo
PYTHONPATH=src python3 -m vibe_review fault-replay --count 511 --trials 9
PYTHONPATH=src python3 -m vibe_review bench --count 1024
```

演示登记装夹、启用模型、导入脉冲，生成审核结论，完成一次单件复测回件并读取台账变更。

## 试验台录制

`--db` 选用同一状态文件。`review-csv bench-4 3 sample_data/burst-cycle.csv` 读取已登记装夹的窗口。`request /routes` 枚举包括录制入档、标定、复核和工单在内的接口。字段及运行次序见 `docs/SPEC.md`，数据职责见 `docs/DESIGN.md`。

## 可选容器启动

`docker compose up -d --build` 后 18592 提供 HTTP 业务入口及 `/healthz`。状态保存在 `bench-data`。结束可执行 `docker compose down`。
