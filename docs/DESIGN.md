# 数据路径

`sensing` 归一采集单位、检查脉冲身份及采样时钟，按装夹存档。`envelopes` 生成时间阶梯、残差统计及速率。`regimes` 保存台架安装历史和驱动程序验收信息。`baseline` 持有独立版本的试验预测和适用世代。

`reports` 使用试样通道和命令幅度生成复核记录，同一记录可从 SQLite 回读。驱动通道用于覆盖和程序观测。`reports.contrast` 与 `sensing.pairing` 在同一装夹范围内按脉冲身份配对两路证据，同时计算命令残差与实际驱动条件残差，把驱动自身变化（`drive-shift`）与试样偏差（`specimen-deviation`）分开；冲突、引用缺失、归属越界和幅度覆盖不足显式上报，绝不能给放行结论。

`docket` 接收操作者复测结论。工单在预约时即快照所属装夹（fixture、epoch、specimen）与预约要求 `requirement`，回件只按原归属写入台账，避免上一世代工单误改当前世代；`machine_quota` 保证每台架每班次至多一次追加实测，重复打开与重启均幂等。`reservation.choose_action` 实现单次预约策略：证据冲突或不足、或属于驱动变化时优先 `sweep`（可更新整个装夹世代后续复核的适用性），仅当完整两路证据把超差定位到试件本身时才选 `piece`（独立仪器复测，只决定该试件去向）。CLI 的 `walkthrough` 用 `sample_data/burst-cycle.csv` 逐次落地全部业务场景，结果写入 `docs/walkthrough-result.json`。`fault-replay` 和 `bench` 用小型可复现录制逐次运行实际统计流程。
