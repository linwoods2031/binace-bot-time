import streamlit as st
import backtest_engine
import pandas as pd
import traceback

st.set_page_config(layout="wide", page_title="Binance Bot Dashboard")

st.title("🤖 币安量化回测系统 (重构版)")

# --- Sidebar ---
with st.sidebar:
    st.header("⚙️ 参数设置")
    surge_threshold = st.number_input("暴涨阈值 (Surge)", 0.01, 0.20, 0.07, 0.01)
    leverage = st.number_input("杠杆倍数 (Leverage)", 1, 20, 5)
    take_profit = st.number_input("止盈 (TP)", 0.01, 0.50, 0.05, 0.01)
    stop_loss = st.number_input("止损 (SL)", 0.001, 0.10, 0.01, 0.001)
    
    st.divider()
    if st.button("🔄 重新加载数据"):
        st.cache_data.clear()
        st.success("缓存已清除")

# --- Main Logic ---
if st.button("🚀 开始回测 (Start Backtest)", type="primary"):
    status_text = st.empty()
    status_text.info("正在初始化回测引擎...")
    
    try:
        engine = backtest_engine.BacktestEngine()
        status_text.info("正在计算策略信号...")
        
        # Run Backtest
        result = engine.precompute_replay(
            {'surge_threshold': surge_threshold},
            {'leverage': int(leverage), 'stop_loss': stop_loss, 'take_profit': take_profit},
            ignore_hours=[]
        )
        
        if not result or not result.get('frames'):
            status_text.error("未找到符合条件的交易信号。")
        else:
            frames = result['frames']
            last_frame = frames[-1]
            status_text.success(f"回测完成！共生成 {len(frames)} 帧数据。")
            
            # --- Results Display ---
            # 1. Metrics
            m1, m2, m3 = st.columns(3)
            m1.metric("最终权益 (Equity)", f"${last_frame['equity']:.2f}")
            m2.metric("最终余额 (Balance)", f"${last_frame['balance']:.2f}")
            roi = (last_frame['equity'] - 1000) / 1000 * 100
            m3.metric("ROI", f"{roi:.2f}%")
            
            st.divider()
            
            # 2. Trade Log
            st.subheader("📜 交易记录")
            # Use the trade history from the last frame which contains full history
            # Or better, check if result has 'trade_history' directly? No, engine returns frames.
            # But wait, did we put full history in last frame? Yes, portfolio.trade_history
            trade_history = last_frame.get('trade_history', [])
            
            if trade_history:
                df = pd.DataFrame(trade_history)
                # Simple formatting
                if 'Time' in df.columns:
                    df['Time'] = df['Time'].apply(lambda x: str(x)[5:16] if x else "")
                
                st.dataframe(df, use_container_width=True)
            else:
                st.info("无交易记录")
            
            st.divider()
            st.subheader("📈 市场走势 (BTCUSDT)")
            
            context = result.get('context', {})
            if context and 'BTCUSDT' in context:
                import plotly.graph_objects as go
                from datetime import datetime
                
                # Helper to safely slice lists
                def safe_slice(lst, n):
                    return lst[-n:] if len(lst) > n else lst

                # Data Prep
                limit = 300 # Show last 300 bars to prevent crash
                
                timestamps = context['BTCUSDT']['timestamps']
                dates = [datetime.fromtimestamp(t/1000) for t in safe_slice(timestamps, limit)]
                
                opens = safe_slice(context['BTCUSDT']['open'], limit)
                highs = safe_slice(context['BTCUSDT']['high'], limit)
                lows = safe_slice(context['BTCUSDT']['low'], limit)
                closes = safe_slice(context['BTCUSDT']['close'], limit)
                
                fig = go.Figure(data=[go.Candlestick(
                    x=dates,
                    open=opens, high=highs, low=lows, close=closes,
                    name='BTCUSDT'
                )])
                
                fig.update_layout(
                    title=f"BTCUSDT (最近 {len(dates)} 周期)", 
                    height=500,
                    margin=dict(l=0, r=0, t=30, b=0)
                )
                fig.update_xaxes(rangeslider_visible=False)
                
                st.plotly_chart(fig, use_container_width=True)
                
                # --- Plot Other Symbols (Focus) ---
                for sym, data in context.items():
                    if sym == 'BTCUSDT': continue
                    
                    st.divider()
                    st.subheader(f"🎯 焦点币种: {sym}")
                    
                    # Prepare Data
                    c_timestamps = data['timestamps']
                    c_dates = [datetime.fromtimestamp(t/1000) for t in safe_slice(c_timestamps, limit)]
                    c_opens = safe_slice(data['open'], limit)
                    c_highs = safe_slice(data['high'], limit)
                    c_lows = safe_slice(data['low'], limit)
                    c_closes = safe_slice(data['close'], limit)
                    
                    fig_focus = go.Figure(data=[go.Candlestick(
                        x=c_dates, open=c_opens, high=c_highs, low=c_lows, close=c_closes,
                        name=sym
                    )])
                    
                    # Add Signals
                    sym_buy_x, sym_buy_y = [], []
                    sym_sell_x, sym_sell_y = [], []
                    
                    for t in trade_history:
                        if t['Symbol'] == sym:
                            try:
                                dt = datetime.fromisoformat(t['Time'])
                                # Check if in range
                                if len(c_dates) > 0 and dt >= c_dates[0]:
                                    if t['Action'] == 'OPEN':
                                        sym_buy_x.append(dt)
                                        sym_buy_y.append(float(t['Price']))
                                    elif t['Action'] in ['TP', 'SL']:
                                        sym_sell_x.append(dt)
                                        sym_sell_y.append(float(t['Price']))
                            except:
                                pass # Ignore parse errors
                    
                    if sym_buy_x:
                        fig_focus.add_trace(go.Scatter(
                            x=sym_buy_x, y=sym_buy_y, mode='markers', name='买入 (Open)',
                            marker=dict(symbol='triangle-up', size=12, color='green')
                        ))
                    if sym_sell_x:
                        fig_focus.add_trace(go.Scatter(
                            x=sym_sell_x, y=sym_sell_y, mode='markers', name='卖出 (Close)',
                            marker=dict(symbol='triangle-down', size=12, color='red')
                        ))
                    
                    fig_focus.update_layout(height=400, margin=dict(l=0,r=0,t=30,b=0))
                    fig_focus.update_xaxes(rangeslider_visible=False)
                    st.plotly_chart(fig_focus, use_container_width=True)
                    
            else:
                st.info("无 Context 数据用于绘图")
                
    except Exception as e:
        status_text.error(f"❌ 系统错误: {e}")
        st.code(traceback.format_exc())
