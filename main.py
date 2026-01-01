import os
import argparse
import pandas as pd
import json
import time
from datetime import datetime
from utils.data_loader import DataLoader
from modules.trend_algo import TrendAnalyzer
from modules.stats_analyzer import StatsAnalyzer
import glob

def save_status(filepath, progress, total, current_symbol, trends_count, start_time):
    """保存运行状态供监控"""
    elapsed = time.time() - start_time
    # 估算剩余时间
    if progress > 0:
        avg_time_per_item = elapsed / progress
        remaining_items = total - progress
        eta_seconds = remaining_items * avg_time_per_item
    else:
        eta_seconds = 0
        
    status = {
        "status": "running" if progress < total else "completed",
        "last_update": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "progress": {
            "current": progress,
            "total": total,
            "percent": round((progress / total) * 100, 2)
        },
        "current_task": f"Processing {current_symbol}",
        "stats": {
            "trends_found": trends_count
        },
        "performance": {
            "elapsed_time": f"{elapsed:.1f}s",
            "eta": f"{eta_seconds/60:.1f}m"
        }
    }
    
    try:
        with open(filepath, 'w') as f:
            json.dump(status, f, indent=2)
    except Exception:
        pass # 忽略写入冲突

def main():
    parser = argparse.ArgumentParser(description='Binance Bot - 主力清洗统计分析')
    parser.add_argument('--full', action='store_true', help='执行全量模式 (下载所有币种)')
    args = parser.parse_args()

    print("=== Binance Bot: 主力清洗统计分析系统 ===")
    
    # 记录开始时间
    start_time = time.time()
    status_file = "bot_status.json"
    
    # 1. 初始化
    loader = DataLoader()
    trend_analyzer = TrendAnalyzer(
        max_pullback_pct=loader.config['trend_settings']['max_pullback_pct'],
        min_trend_gain_pct=loader.config['trend_settings']['min_trend_gain_pct']
    )
    stats_analyzer = StatsAnalyzer()
    
    # 2. 获取目标币种
    # 优先级: 命令行参数 --full > 配置文件 fetch_all_symbols > 配置文件 symbols_to_fetch
    fetch_all = args.full or loader.config['data_settings'].get('fetch_all_symbols', False)
    
    if fetch_all:
        print("🚀 模式: 全量扫描 (所有 USDT 合约)")
        symbols = loader.get_all_usdt_symbols()
    else:
        print("🛠️ 模式: 开发测试 (仅特定币种)")
        symbols = loader.config['data_settings'].get('symbols_to_fetch', ['BNB/USDT'])
        
    print(f"目标分析币种数量: {len(symbols)}")
    
    all_trends = []
    total_trends_count = 0
    
    # 初始化状态
    save_status(status_file, 0, len(symbols), "Starting...", 0, start_time)
    
    # 3. 循环处理每个币种
    for i, symbol in enumerate(symbols):
        # 更新状态
        save_status(status_file, i, len(symbols), symbol, total_trends_count, start_time)
        
        safe_symbol = symbol.replace('/', '_')
        print(f"[{i+1}/{len(symbols)}] 处理 {symbol} ...")
        
        # 3.1 检查/下载数据
        # 检查本地是否有近期缓存？为了简单起见，我们先尝试读取，如果不存在或强制更新则下载
        # 这里为了演示，我们假设如果文件存在就不下载了，除非手动删除 data 目录
        file_path = f"data/{safe_symbol}_{loader.config['data_settings']['timeframe']}.csv"
        
        if os.path.exists(file_path):
            print(f"  -> 读取本地缓存: {file_path}")
            try:
                df = pd.read_csv(file_path)
                df['timestamp'] = pd.to_datetime(df['timestamp'])
            except Exception as e:
                print(f"  -> ⚠️ 读取失败: {e}")
                continue
        else:
            print(f"  -> 下载历史数据...")
            try:
                df = loader.fetch_historical_data(symbol)
                if not df.empty:
                    loader.save_to_cache(df, symbol)
                else:
                    print(f"  -> ⚠️ 无数据，跳过")
                    continue
            except Exception as e:
                print(f"  -> ⚠️ 下载异常: {e}")
                continue
                
        # 3.2 识别趋势
        trends = trend_analyzer.identify_unbroken_trends(df)
        if not trends.empty:
            trends['symbol'] = symbol
            all_trends.append(trends)
            count = len(trends)
            total_trends_count += count
            print(f"  -> 发现 {count} 个单边趋势")
        else:
            print(f"  -> 未发现显著趋势")
            
    # 完成状态
    save_status(status_file, len(symbols), len(symbols), "Completed", total_trends_count, start_time)
            
    # 4. 汇总分析
    if not all_trends:
        print("\n⚠️ 未在任何币种中发现符合条件的趋势。")
        return

    full_trends_df = pd.concat(all_trends, ignore_index=True)
    print(f"\n=== 分析完成 ===")
    print(f"总计分析趋势样本: {len(full_trends_df)} 个")
    
    # 4.1 涨幅分布
    dist = stats_analyzer.analyze_distribution(full_trends_df)
    print("\n[涨幅分布概览]")
    print(dist[['bin_start', 'bin_end', 'count', 'percentage']].to_string(index=False))
    
    # 4.2 目标位聚类检查 (30%, 50%, 100%)
    targets = loader.config['stats_thresholds']['targets']
    clusters = stats_analyzer.check_clusters(full_trends_df, targets=targets)
    
    print("\n[关键心理阈值验证]")
    for target, stats in clusters.items():
        print(f"  目标涨幅 {target*100}% (±5%): 命中 {stats['count']} 次 (占比 {stats['percentage']*100:.2f}%)")
        
    # 保存结果
    full_trends_df.to_csv("results_trends.csv", index=False)
    print("\n详细趋势列表已保存至 results_trends.csv")

if __name__ == "__main__":
    main()
