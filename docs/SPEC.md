# 数据与接口

`GET /healthz` 检查数据库，`GET /routes` 列出可 POST 的 JSON 路由。`request` 子命令调用相同业务。

`/regimes/register` 接受 `fixture,specimen,epoch`，并可设 `mounting,limit,min_pulses,time_span`。`/models/save` 接受 `version,slope` 和可选 `intercept,reference,floor`；`/models/install` 将版本绑定到 `fixture,epoch`。`/models/calibrate` 用提交的样本通道拟合版本，必须有足够的输入幅度变化。

脉冲由 `key,fixture,specimen,epoch,tick,channel,command,observed` 组成，`channel` 是 `drive` 或 `sample`。可选 `quality` 是 0 至 1 间的质量权重，单位为 `relative` 或 `milli`。同一通道身份可幂等重投。`/recording/save` 接受 `id,pulses`。`/review/run` 接受 `fixture,epoch` 及 `pulses` 或 `capture`。报告保留模型版、预测值、残差和条件区间摘要。

`/work/open` 接受 `id,assessment,kind,shift,operator`，动作 `piece` 或 `sweep`。`/work/return` 接受 `id,operator,result`，填写 `verdict`（`within-limit` 或 `outside-limit`）、`source,note,values`。`/work/disposition` 查询某个 `fixture,epoch` 的台账状态。
