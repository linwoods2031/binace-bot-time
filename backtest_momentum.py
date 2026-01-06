import pandas as pd
import numpy as np
import os
import sys

# -----------------------------------------------------------------------------
# 配置参数
# -----------------------------------------------------------------------------
# 入场参数
SURGE_THRESHOLD = 0.07      # 15分钟涨幅阈值 (7%)
CONSOLIDATION_CANDLES = 2   # 盘整K线数量 (30分钟 = 2 * 15m)
PULLBACK_RATIO = 0.5        # 回调不破比例 (0.5 = 实体中点)

# 趋势识别 (ZigZag)
ZIGZAG_DEVIATION = 0.05     # 5% 偏差作为波段转折标准

# 止盈止损参数
TRAILING_SL_PCT = 0.07      # 移动止损 (7%)
TP_TARGET_RATIO = 0.5       # 止盈目标 = 入场价 + (趋势幅度 * 0.5)
TP_GRID_STEP_RATIO = 0.1    # 网格步长 = 趋势幅度 * 0.1

DATA_DIR = "data"           # 数据目录
RESULTS_FILE = "results_momentum.csv"

# -----------------------------------------------------------------------------
# 辅助类：策略模块化
# -----------------------------------------------------------------------------
class ExitStrategy:
    """
    基类：管理持仓的退出逻辑 (止盈/止损)
    """
    def __init__(self, entry_price, entry_time, context):
        self.entry_price = entry_price
        self.entry_time = entry_time
        self.context = context # 包含趋势起点、幅度等上下文
        self.is_active = True
        self.result = None
        self.highest_price = entry_price

    def update(self, current_candle):
        """
        每根K线更新一次，返回 (is_active, trade_result)
        """
        raise NotImplementedError

class GridTrendExit(ExitStrategy):
    """
    战术：趋势网格止盈 + 移动止损
    逻辑：
    1. 目标位基于'趋势幅度' (Trend Start -> Surge High)
    2. 首个目标 = Entry + Amplitude * 0.5
    3. 网格步长 = Amplitude * 0.1
    4. 移动止损 = 最高价回落 7%
    """
    def __init__(self, entry_price, entry_time, context):
        super().__init__(entry_price, entry_time, context)
        
        self.trend_start = context.get('trend_start_price', entry_price * 0.95)
        # 用户定义：趋势幅度 = ZigZag起点价格 * 50%
        # 这代表我们预期的"主升浪"级别是翻倍行情的50%幅度
        self.trend_amplitude = self.trend_start * 0.50
        
        # 确保幅度为正 (防御性)
        if self.trend_amplitude <= 0:
            self.trend_amplitude = entry_price * 0.05

        # 首个止盈目标 = 入场价 + (趋势幅度 * TP_TARGET_RATIO)
        # 例如：起点100，幅度50。TP_TARGET_RATIO=0.5 -> 目标=入场+(50*0.5)=入场+25
        self.tp_start_price = entry_price + (self.trend_amplitude * TP_TARGET_RATIO)
        
        # 网格步长 = 趋势幅度 * TP_GRID_STEP_RATIO
        # 例如：幅度50，StepRatio=0.1 -> 步长=5
        self.tp_step = self.trend_amplitude * TP_GRID_STEP_RATIO
        
        # 记录已达成的网格层级 (0代表未达到起点，1代表达到起点，2代表起点+1个步长...)
        self.max_grid_level = -1 
        
        # 止损价
        self.sl_pct = TRAILING_SL_PCT

    def update(self, candle):
        if not self.is_active:
            return False, self.result

        curr_high = candle['high']
        curr_low = candle['low']
        curr_open = candle['open']
        curr_time = candle['timestamp']

        # 1. 更新移动止损基准
        if curr_high > self.highest_price:
            self.highest_price = curr_high

        # 2. 检查止损触发
        sl_price = self.highest_price * (1 - self.sl_pct)
        if curr_low < sl_price:
            # 触发止损
            exit_price = sl_price
            if curr_open < sl_price:
                exit_price = curr_open # 跳空低开
            
            pnl = (exit_price - self.entry_price) / self.entry_price
            
            self.result = {
                'exit_time': curr_time,
                'exit_price': exit_price,
                'pnl': pnl,
                'reason': 'Trailing SL',
                'max_grid_level': self.max_grid_level
            }
            self.is_active = False
            return False, self.result

        # 3. 检查网格止盈 (记录最高触及层级)
        # 假设: 这是一个模拟回测，我们不分批减仓，而是记录"如果用了网格，能吃到多少层"
        # 或者: 按照混合收益计算 (复杂)
        # 这里为了验证策略有效性，我们主要看"最终平仓收益"，但附加记录"最高触及的网格目标"
        if curr_high >= self.tp_start_price:
            # 计算当前最高能触及第几层
            # Price = TP_Start + Level * Step
            # Level = (Price - TP_Start) / Step
            level = int((curr_high - self.tp_start_price) / self.tp_step)
            if level > self.max_grid_level:
                self.max_grid_level = level

        return True, None

# -----------------------------------------------------------------------------
# 辅助函数：ZigZag 计算
# -----------------------------------------------------------------------------
def calculate_zigzag_pivots(df, deviation=0.05):
    """
    快速计算 ZigZag 转折点 (High/Low)
    返回: List of (index, price, type) where type is 1 (High) or -1 (Low)
    """
    pivots = []
    
    if df.empty:
        return pivots
        
    # 初始化
    last_pivot_price = df.iloc[0]['close']
    last_pivot_idx = 0
    last_pivot_type = 0 # 0: Unknown, 1: High, -1: Low
    
    # 简单实现：
    # 寻找初始方向
    # 假设第一个显著波动决定方向
    
    for i in range(1, len(df)):
        price = df.iloc[i]['close'] # 使用收盘价简化，或者使用 High/Low 更精确
        # 这里为了速度和抗噪，使用 Close
        
        change = (price - last_pivot_price) / last_pivot_price
        
        if last_pivot_type == 0:
            if change > deviation:
                last_pivot_type = 1 # High candidate
                last_pivot_price = price
                last_pivot_idx = i
            elif change < -deviation:
                last_pivot_type = -1 # Low candidate
                last_pivot_price = price
                last_pivot_idx = i
        elif last_pivot_type == 1: # 目前在找 High
            if price > last_pivot_price:
                last_pivot_price = price
                last_pivot_idx = i
            elif change < -deviation: # 反转 -> 确立之前的 High，开始找 Low
                pivots.append((last_pivot_idx, last_pivot_price, 1))
                last_pivot_type = -1
                last_pivot_price = price
                last_pivot_idx = i
        elif last_pivot_type == -1: # 目前在找 Low
            if price < last_pivot_price:
                last_pivot_price = price
                last_pivot_idx = i
            elif change > deviation: # 反转 -> 确立之前的 Low，开始找 High
                pivots.append((last_pivot_idx, last_pivot_price, -1))
                last_pivot_type = 1
                last_pivot_price = price
                last_pivot_idx = i
                
    # 添加最后一个 pivot candidate
    if last_pivot_type != 0:
        pivots.append((last_pivot_idx, last_pivot_price, last_pivot_type))
        
    return pivots

def find_last_low_pivot(pivots, current_idx):
    """
    在 pivots 中查找 current_idx 之前的最近一个 Low pivot
    """
    # 逆序查找
    for i in range(len(pivots) - 1, -1, -1):
        idx, price, p_type = pivots[i]
        if idx < current_idx and p_type == -1:
            return price
    return None

# -----------------------------------------------------------------------------
# 回测逻辑
# -----------------------------------------------------------------------------
def run_backtest_file(filepath):
    try:
        df = pd.read_csv(filepath)
        if df.empty or len(df) < 50:
            return []
        
        # 确保按时间排序
        if 'timestamp' in df.columns:
            df = df.sort_values('timestamp').reset_index(drop=True)
            
        # 预计算 ZigZag
        pivots = calculate_zigzag_pivots(df, deviation=ZIGZAG_DEVIATION)
        
        trades = []
        i = 0
        n = len(df)
        
        while i < n - CONSOLIDATION_CANDLES - 1:
            # 1. 识别大阳线 (Surge Candle at i)
            open_price = df.loc[i, 'open']
            close_price = df.loc[i, 'close']
            
            if open_price == 0:
                i += 1
                continue
                
            surge_pct = (close_price - open_price) / open_price
            
            if surge_pct > SURGE_THRESHOLD:
                # 2. 检查后续盘整 (i+1, i+2)
                surge_midpoint = open_price + (close_price - open_price) * (1 - PULLBACK_RATIO)
                
                is_valid_setup = True
                for j in range(1, CONSOLIDATION_CANDLES + 1):
                    if i + j >= n:
                        is_valid_setup = False
                        break
                    # 检查最低价是否跌破中点
                    if df.loc[i+j, 'low'] < surge_midpoint:
                        is_valid_setup = False
                        break
                
                if is_valid_setup:
                    # 3. 准备开仓上下文
                    entry_idx = i + CONSOLIDATION_CANDLES + 1
                    if entry_idx >= n:
                        break
                        
                    entry_price = df.loc[entry_idx, 'open']
                    entry_time = df.loc[entry_idx, 'timestamp']
                    
                    # 查找趋势起点 (ZigZag Low)
                    trend_start_price = find_last_low_pivot(pivots, i)
                    if trend_start_price is None:
                        # 兜底：如果找不到，就用大阳线开盘价
                        trend_start_price = open_price
                    
                    # 上下文
                    context = {
                        'trend_start_price': trend_start_price,
                        'surge_high_price': close_price, # 或者最高价
                        'surge_pct': surge_pct
                    }
                    
                    # 4. 初始化策略执行器 (这里应用战术集合)
                    strategy = GridTrendExit(entry_price, entry_time, context)
                    
                    # 5. 模拟持仓
                    k = entry_idx
                    trade_result = None
                    
                    while k < n:
                        candle = df.iloc[k]
                        is_active, result = strategy.update(candle)
                        
                        if not is_active:
                            # 交易结束
                            result['symbol'] = os.path.basename(filepath).replace('.csv', '')
                            result['entry_time'] = entry_time
                            result['entry_price'] = entry_price
                            result['surge_pct'] = surge_pct
                            result['trend_start'] = trend_start_price
                            trades.append(result)
                            break
                        
                        k += 1
                    
                    # 避免重叠开仓 (保守起见，从平仓位置继续，或者简单的 i+1)
                    # 为了测试更多样本，我们允许重叠逻辑（只要满足Setup），但实际交易中可能要互斥。
                    # 这里暂且 i += 1 
                    i += 1
                else:
                    i += 1
            else:
                i += 1
                
        return trades

    except Exception as e:
        print(f"Error processing {filepath}: {e}")
        return []

# -----------------------------------------------------------------------------
# 主程序
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    all_trades = []
    
    # 遍历数据目录 (在 VPS 上是 /root/projects/binance-bot/data)
    # 在本地测试时需调整
    if os.path.exists(DATA_DIR):
        files = [f for f in os.listdir(DATA_DIR) if f.endswith(".csv")]
        print(f"Found {len(files)} files in {DATA_DIR}")
        
        for f in files:
            filepath = os.path.join(DATA_DIR, f)
            trades = run_backtest_file(filepath)
            all_trades.extend(trades)
            
    else:
        print(f"Data directory {DATA_DIR} not found.")

    # 统计结果
    if all_trades:
        df_res = pd.DataFrame(all_trades)
        print(f"Total Trades: {len(df_res)}")
        print(f"Average PnL: {df_res['pnl'].mean() * 100:.2f}%")
        print(f"Win Rate: {(df_res['pnl'] > 0).mean() * 100:.2f}%")
        
        # 保存详细结果
        df_res.to_csv(RESULTS_FILE, index=False)
        print(f"Results saved to {RESULTS_FILE}")
    else:
        print("No trades found.")
