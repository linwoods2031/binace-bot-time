# 终极诊断：Streamlit 状态管理崩溃

既然**极简模式**（直接渲染 JSON）能跑通，而**计算成功提示模式**（存储到 session_state 并 rerun）白屏，结论只有一个：
**`st.session_state` 无法存储 `frames` 这个巨大的列表。**

虽然 2880 帧看起来不多，但如果每个帧里包含了完整的 `positions` 字典、`trade_history` 列表副本等，内存占用可能会指数级膨胀，导致 Streamlit 序列化 `session_state` 给前端时崩溃。

## 验证假设
我们将修改 `dashboard.py`，**不把 `frames` 存入 `session_state`**，而是直接在回调里显示结果。
如果这样能显示，那就证实了是 `session_state` 的锅。

## 解决方案
如果证实是 `session_state` 存不下，我们必须**优化数据结构**：
1.  **不要存全量帧**：只存必要的数据（如 timestamps, equity curve），其他数据按需从磁盘加载（或者是重新计算？不现实）。
2.  **大幅精简帧数据**：
    *   `trade_history`: 没必要每一帧都存一份完整的 copy。只需要存**增量**或者只在最后一帧存一份完整的。
    *   `positions`: 同理。

**当前 `BacktestEngine` 的逻辑**：
```python
            replay_frames.append({
                # ...
                'trade_history': portfolio.trade_history[-20:], # 只有最近20条？那还行。
                'positions': portfolio.positions.copy(), # 这是一个字典拷贝
                # ...
            })
```
如果持仓很多，这个 copy 会很大。但回测里持仓通常只有几个。

**真正的疑点**：
`frames` 列表本身。2880 个字典。每个字典即使只有 1KB，总共也才 3MB。Streamlit 不应该挂。
除非... 里面混入了什么**不能序列化的东西**（虽然我们做了 `_clean`，但可能还有漏网之鱼，比如 `signals` 里的对象？）。

## 执行计划
1.  **极简验证 V2**：修改 `dashboard.py`，计算后**不存 session_state**，直接 `st.write(len(frames))`。如果这个不白屏，那就是 session_state 的问题。
2.  **如果 V2 成功**：逐步排查 `frames` 里哪个字段导致 session_state 爆炸。

请批准执行 V2 验证。
