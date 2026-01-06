# Bot 风控架构优化方案

你指出的问题非常关键：**在同一账户下运行多个 Bot 实例会导致风控失效和资金管理冲突。** 

目前的 `live_grid_bot.py` 逻辑是“独占式”的，默认自己拥有账户的所有资金控制权。如果多个实例操作同一个账户，必然会发生：
1.  **资金冲突**：Bot A 盈利想提现，Bot B 亏损想补仓，两者互相抢夺资金。
2.  **仓位混乱**：两个 Bot 可能对同一个币种同时开单，导致仓位叠加或互相平仓。

## 核心建议：使用子账户 (Sub-accounts) 进行物理隔离

这是量化交易领域的标准最佳实践。

### 1. 架构调整建议
*   **物理隔离**：为每个 Bot 策略创建一个独立的 **Binance 子账户 (Sub-account)**。
    *   Binance 支持子账户功能（企业认证或 VIP1+ 个人用户通常更容易申请，普通用户也可尝试申请或使用多账户）。
    *   子账户之间资金完全隔离，互不影响。
*   **配置对应**：
    *   `Bot Instance A` -> `.env` (API Key A) -> `Sub-account A`
    *   `Bot Instance B` -> `.env.sub1` (API Key B) -> `Sub-account B`

### 2. 代码级安全增强 (本次计划)

为了防止配置错误导致“多个实例意外连接到同一个账户”，我建议在代码中增加以下安全检查：

#### 2.1 增加账户身份校验 (Identity Check)
启动时调用 API 获取当前账户的 `uid` 或 `email`，并打印在日志中。
*   **目的**：运维人员在启动时可以直观看到 `main` 和 `sub1` 是否连接了不同的账户。

#### 2.2 增加白名单机制 (Whitelist)
虽然子账户是最佳方案，但如果必须在同一账户运行（如资金不足以拆分），则必须通过**交易对隔离**来实现“软隔离”。
*   **实现**：在 `.env` 中增加 `SYMBOLS_WHITELIST` 配置。
    *   Bot A: `SYMBOLS_WHITELIST=["BTC/USDT", "ETH/USDT"]`
    *   Bot B: `SYMBOLS_WHITELIST=["SOL/USDT", "DOGE/USDT"]`
*   **限制**：这种模式下，**必须禁用**全局资金划转功能 (`PortfolioManager` 中的 `transfer`)，改为固定金额仓位管理，否则资金池依然是混用的。

## 实施计划

我将修改 `live_grid_bot.py`，加入以下功能来响应你的风控需求：

1.  **启动自检**：在 `GridBot.__init__` 中调用 `exchange.privateGetAccountApiTradingStatus()` 或类似接口获取账户唯一标识 (UID)，并在日志中高亮显示。
2.  **交易对过滤**：
    *   从环境变量读取 `SYMBOLS_ALLOWED`（白名单）。
    *   如果设置了白名单，强制过滤 `self.symbols`，确保 Bot 只操作被允许的币种。
3.  **资金管理安全锁**：
    *   增加环境变量 `ENABLE_TRANSFER` (默认为 True)。
    *   如果用户是在同一账户跑多实例（即没有物理隔离），建议设置为 `False`，防止 Bot 互相划转资金。

是否确认执行此代码修改计划？
