# 数据与接口

`GET /healthz` 检查数据库，`GET /routes` 列出可 POST 的 JSON 路由。`request` 子命令调用相同业务。

`/regimes/register` 接受 `fixture,specimen,epoch`，并可设 `mounting,limit,min_pulses,time_span`。`/models/save` 接受 `version,slope` 和可选 `intercept,reference,floor`；`/models/install` 将版本绑定到 `fixture,epoch`。`/models/calibrate` 用提交的样本通道拟合版本，必须有足够的输入幅度变化。

脉冲由 `key,fixture,specimen,epoch,tick,channel,command,observed` 组成，`channel` 是 `drive` 或 `sample`。可选 `quality` 是 0 至 1 间的质量权重，单位为 `relative` 或 `milli`。同一通道身份可幂等重投。`/recording/save` 接受 `id,pulses`。`/review/run` 接受 `fixture,epoch` 及 `pulses` 或 `capture`。报告保留模型版、预测值、残差和条件区间摘要。

`/work/open` 接受 `id,assessment,kind,shift,operator`，动作 `piece` 或 `sweep`。`/work/reserve` 接受同样字段并增加 `demands`（默认 `["sweep","piece"]`）与录制（`pulses` 或 `capture`），按一次机时策略选定动作后直接返回可领取工单。每台架每班次只保留一个机时名额（`machine_quota`），重试或重启重复打开同一工单不再次占用，第二个需求会被拒绝。`/work/return` 接受 `id,operator,result`，填写 `verdict`（`within-limit` 或 `outside-limit`）、`source,note,values`；`piece` 还必须带 `independent:true` 且 `values` 非空（独立验收仪器的实测读数），`sweep` 必须带归档 `capture`，由两路对照校验同一装夹世代、无配对冲突且覆盖至少两个受控幅度，结论与 `verdict` 矛盾时拒绝。审批文本不能替代实测证据。`/work/quota` 查询台架班次的机时占用，`/work/show` 完整读回工单，含预约要求 `requirement` 与归属 `scope`（fixture、epoch、specimen）。`/work/disposition` 查询某个 `fixture,epoch` 的台账状态。

回件始终按工单打开时绑定的原装夹世代审核并只写入该 `(fixture,epoch,specimen)`；回件前已换装、同名试件出现在新世代时，旧工单不影响新世代的处置与可用性。

## 驱动对照 `/review/contrast`

接受 `fixture,epoch` 及 `pulses` 或 `capture`。可用对照要求同一台架、试件、装夹世代与脉冲身份（`key`）同时出现在 `drive` 与 `sample` 通道，两通道时钟相差不超过一拍，且双方 `quality>0`。相同证据重投沿用录制去重，只计一次。身份被交换、时钟超差、引用缺失、归属冲突或只覆盖部分受控幅度都会进入 `conflicts` 或 `evidence_gaps`，此时 `releaseable=false`、结论为 `inconclusive`，不能放行。

每个配对同时保留两路读数：`command_residual` 是试样读数相对原命令预测（旧模型作用于命令幅度）的残差，`drive_residual` 是相对旧传递模型在实际驱动条件下预测的残差，另附 `drive_shift`。命令残差超差而驱动残差在限内且驱动确有偏移时结论为 `drive-shift`（试样仍满足旧关系，可在补扫后放行）；驱动残差仍超差时为 `specimen-deviation`（装夹件或试件本身跑偏）。零残差、低权重与历史模型复核仍由 `/review/run` 原样保留。
