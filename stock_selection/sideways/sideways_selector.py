import os
os.environ['MKL_THREADING_LAYER'] = 'GNU'
import pandas as pd
import numpy as np
import glob
import shutil
import argparse
from datetime import datetime
import logging

# --- Setup Logging ---
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s',
    filename='../../log.log',
    filemode='w' # 'w' 表示每次运行都覆盖旧的日志文件
)


# --- Constants ---
# Strategy Parameters
CONSOLIDATION_WINDOW = 40      # ~2 months of trading days to check for consolidation
ENDPOINT_PROXIMITY_THRESHOLD = 0.03 # Max difference between the start and end price of the window.

# --- Dynamic Threshold Parameters ---
HISTORICAL_VOLATILITY_WINDOW = 250 # ~1 year, for calculating baseline volatility
VOLATILITY_BAND_MULTIPLIER = 2.0   # Multiplier for historical volatility to define the consolidation band width.
MAX_BODY_RATIO_MULTIPLIER = 2.5    # Multiplier for historical volatility to define the max daily candle body ratio.

MIN_DATA_POINTS = HISTORICAL_VOLATILITY_WINDOW # Minimum data required to calculate historical volatility.

# --- Helper Functions (Referenced from volume_shrink_after_spike_selector.py) ---

def get_stock_category(stock_code):
    """
    根据股票代码返回对应的交易所和板块目录名。
    """
    normalized_code = stock_code.replace('_', '')
    if normalized_code.startswith('sh'):
        code_numeric_part = normalized_code[2:5]
        if code_numeric_part == '688':
            return 'SH', '科创板'
        elif code_numeric_part in ('600', '601', '603', '605'):
            return 'SH', '主板'
    elif normalized_code.startswith('sz'):
        code_numeric_part = normalized_code[2:5]
        if code_numeric_part in ('300', '301', '302'):
            return 'SZ', '创业板'
        elif code_numeric_part in ('000', '001', '002', '003'):
            return 'SZ', '主板'
    elif normalized_code.startswith('bj'):
        if normalized_code.startswith('bj92') or normalized_code[2] in ('4', '8'):
            return 'BJ', '主板'
    return '未知', '未知'

def is_st_stock(stock_name):
    """
    判断股票是否为ST股票。
    """
    return "ST" in str(stock_name).upper() or "*ST" in str(stock_name).upper()


# --- Main Logic ---

def analyze_stock_for_sideways_opportunity(df, stock_code):
    """
    Analyzes a stock's DataFrame for consolidation opportunities using dynamic, volatility-based thresholds.
    1. The closing prices at the start and end of a 40-day window must be within 3% of each other.
    2. All closing prices within that window must stay within a dynamic band derived from the stock's historical volatility.
    3. No single day's candle body ratio within the window can exceed a dynamic limit derived from the stock's historical volatility.
    """
    logging.info(f"开始为新逻辑分析股票: {stock_code}")
    opportunities = []
    try:
        # --- Pre-calculation Step ---
        # 1. Initial Validation
        if len(df) < MIN_DATA_POINTS:
            logging.warning(f"股票 {stock_code} 数据不足 {MIN_DATA_POINTS} 天，跳过。")
            return []
        if is_st_stock(df['股票名称'].iloc[-1]):
            logging.warning(f"股票 {stock_code} 是ST股票，跳过。")
            return []

        # 2. Calculate Historical Volatility (rolling standard deviation of daily returns)
        df['pct_change'] = df['收盘价'].pct_change()
        df['historical_vol'] = df['pct_change'].rolling(window=HISTORICAL_VOLATILITY_WINDOW).std()
        df.dropna(subset=['historical_vol'], inplace=True)
        df.reset_index(drop=True, inplace=True)

        if len(df) < CONSOLIDATION_WINDOW:
             logging.warning(f"股票 {stock_code} 在计算波动率后数据不足，跳过。")
             return []


        # --- Rolling analysis loop ---
        # Iterate through each day that has enough historical data for the consolidation window
        for i in range(CONSOLIDATION_WINDOW - 1, len(df)):
            current_date_obj = df['交易日期'].iloc[i]
            current_date_str = current_date_obj.strftime('%Y-%m-%d')
            
            # Define the consolidation window slice
            consolidation_slice = df.iloc[i - CONSOLIDATION_WINDOW + 1 : i + 1]
            
            # Get prices for day 'a' (current) and day 'b' (start of window)
            close_a = consolidation_slice['收盘价'].iloc[-1]
            close_b = consolidation_slice['收盘价'].iloc[0]

            # --- Condition 1: Endpoint Price Proximity Check ---
            if close_b == 0:
                logging.debug(f"[{current_date_str}] 跳过: 窗口起始价为0。")
                continue
            
            price_proximity_ratio = abs(close_a - close_b) / close_b
            if price_proximity_ratio > ENDPOINT_PROXIMITY_THRESHOLD:
                logging.debug(f"[{current_date_str}] 条件1失败: 首尾价格差异过大 ({price_proximity_ratio:.2%})")
                continue
            
            logging.info(f"[{current_date_str}] 条件1通过: 首尾价格差异为 {price_proximity_ratio:.2%}")

            # --- Get Dynamic Thresholds for this specific day ---
            current_historical_vol = df['historical_vol'].iloc[i]
            if pd.isna(current_historical_vol) or current_historical_vol == 0:
                logging.debug(f"[{current_date_str}] 跳过: 无效的历史波动率数据。")
                continue

            dynamic_volatility_threshold = current_historical_vol * VOLATILITY_BAND_MULTIPLIER
            dynamic_body_ratio_threshold = current_historical_vol * MAX_BODY_RATIO_MULTIPLIER

            # --- Condition 2: Volatility Check around the new mean ---
            mean_ab = (close_a + close_b) / 2
            if mean_ab == 0:
                logging.debug(f"[{current_date_str}] 跳过: 首尾均价为0。")
                continue

            upper_bound = mean_ab * (1 + dynamic_volatility_threshold)
            lower_bound = mean_ab * (1 - dynamic_volatility_threshold)

            max_close_in_window = consolidation_slice['收盘价'].max()
            min_close_in_window = consolidation_slice['收盘价'].min()

            if max_close_in_window > upper_bound or min_close_in_window < lower_bound:
                logging.debug(f"[{current_date_str}] 条件2失败: 价格超出动态波动范围。阈值 {dynamic_volatility_threshold:.2%}, 范围 [{lower_bound:.2f}, {upper_bound:.2f}]")
                continue
            
            logging.info(f"[{current_date_str}] 条件2通过: 价格在动态波动带内。")

            # --- Condition 3: Daily Candle Body Check ---
            temp_slice = consolidation_slice.copy()
            valid_days = temp_slice[temp_slice['开盘价'] != 0]
            
            if valid_days.empty:
                logging.debug(f"[{current_date_str}] 条件3失败: 窗口期内没有有效的开盘价数据。")
                continue

            daily_body_ratios = abs(valid_days['收盘价'] - valid_days['开盘价']) / valid_days['开盘价']
            max_body_ratio = daily_body_ratios.max()

            if max_body_ratio > dynamic_body_ratio_threshold:
                logging.debug(f"[{current_date_str}] 条件3失败: 存在单日实体波动过大 ({max_body_ratio:.2%}) > 动态阈值 ({dynamic_body_ratio_threshold:.2%})")
                continue
            
            logging.info(f"[{current_date_str}] 条件3通过: 所有单日实体波动均在动态阈值 {dynamic_body_ratio_threshold:.2%} 以内。")

            # If all conditions pass, it's an opportunity
            logging.info(f"[{current_date_str}] *** 发现横盘震荡机会! ***")
            
            current_price = df['收盘价'].iloc[i]
            stock_name = df['股票名称'].iloc[i]

            opportunities.append({
                'code': stock_code,
                'name': stock_name,
                'buy_date': current_date_str,
                'buy_price': f"{current_price:.2f}",
                'endpoint_proximity_ratio': f"{price_proximity_ratio:.2%}",
                'historical_vol_basis': f"{current_historical_vol:.4f}",
                'dynamic_band_threshold': f"{dynamic_volatility_threshold:.2%}",
                'dynamic_body_threshold': f"{dynamic_body_ratio_threshold:.2%}",
                'volatility_band_mean': f"{mean_ab:.2f}",
                'volatility_band_upper': f"{upper_bound:.2f}",
                'volatility_band_lower': f"{lower_bound:.2f}",
                'max_close_in_window': f"{max_close_in_window:.2f}",
                'min_close_in_window': f"{min_close_in_window:.2f}",
                'max_daily_body_ratio': f"{max_body_ratio:.2%}",
            })

    except Exception as e:
        logging.error(f"处理 {stock_code} 时发生严重错误: {e}", exc_info=True)
        return []
    
    logging.info(f"股票 {stock_code} 分析完成，共找到 {len(opportunities)} 个机会。")
    return opportunities

def main():
    parser = argparse.ArgumentParser(description="根据横盘整理和低波动率筛选股票。")
    parser.add_argument('--stock_code', type=str, help="要分析的单个股票代码 (例如: sh600000)。如果未提供，则处理所有股票。", default=None)
    parser.add_argument('--start_date', type=str, help="指定分析的开始日期 (格式: YYYY-MM-DD)。", default="2025-01-01")
    parser.add_argument('--end_date', type=str, help="指定分析的结束日期 (格式: YYYY-MM-DD)。", default="2025-12-31")
    parser.add_argument('--strategy_name', type=str, help="为当前策略命名，用于区分输出文件。", default="sideways_default")
    args = parser.parse_args()

    # --- Data Loading Enhancement ---
    # To ensure the analysis has enough lookback data, we need to load data from the previous year.
    # We calculate the required start year based on the lookback window.
    # A buffer of ~1.5 years should be sufficient (250 trading days + weekends/holidays).
    analysis_start_date = pd.to_datetime(args.start_date)
    required_history_start_date = analysis_start_date - pd.DateOffset(days=int(HISTORICAL_VOLATILITY_WINDOW * 1.5))
    
    source_base_dir = "../../data/processed/"
    start_year = required_history_start_date.year
    end_year = int(args.end_date[:4])
    
    # --- Output Directory Setup ---
    output_dir = f"../../results/{args.strategy_name}_{analysis_start_date.year}-{end_year}/"
    
    print(f"清空并创建目标文件夹: {output_dir}")
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    print("开始扫描所有股票文件以建立索引...")
    stock_files = set()
    for root, _, files in os.walk(source_base_dir):
        for file in files:
            if file.endswith(".csv"):
                stock_files.add(file)
    
    stock_files_to_process = sorted(list(stock_files))
    if args.stock_code:
        stock_files_to_process = [f"{args.stock_code}.csv"]
    
    total_files = len(stock_files_to_process)
    print(f"发现 {total_files} 个独立股票，开始处理...")

    all_opportunities = []
    years_to_process = range(start_year, end_year + 1)

    for i, stock_filename in enumerate(stock_files_to_process):
        stock_code = stock_filename.replace('.csv', '')
        
        if (i + 1) % 100 == 0:
            print(f"  已处理 {i + 1}/{total_files}...")

        exchange, board = get_stock_category(stock_code)
        if exchange == '未知':
            # print(f"警告: 无法识别 {stock_code} 的板块信息，跳过。")
            continue

        list_of_dfs = []
        for year in years_to_process:
            data_dir_for_year = f"{year}_data"
            filepath = os.path.join(source_base_dir, data_dir_for_year, exchange, board, stock_filename)
            
            if os.path.exists(filepath):
                try:
                    temp_df = pd.read_csv(filepath)
                    list_of_dfs.append(temp_df)
                except Exception as e:
                    print(f"读取文件时出错 {filepath}: {e}")
        
        if not list_of_dfs:
            continue
        
        combined_df = pd.concat(list_of_dfs, ignore_index=True)
        combined_df['交易日期'] = pd.to_datetime(combined_df['交易日期'])
        
        logging.info(f"股票 {stock_code}: 已合并 {len(list_of_dfs)} 个年度文件, 共 {len(combined_df)} 行数据。")
        logging.debug(f"合并后日期范围: {combined_df['交易日期'].min()} to {combined_df['交易日期'].max()}")

        # Filter the combined dataframe to the exact date range needed for the analysis plus the lookback period
        combined_df = combined_df[
            (combined_df['交易日期'] >= required_history_start_date) & 
            (combined_df['交易日期'] <= pd.to_datetime(args.end_date))
        ]
        combined_df = combined_df.sort_values(by='交易日期').reset_index(drop=True)

        logging.info(f"筛选后送去分析的数据行数: {len(combined_df)}")
        logging.debug(f"送去分析的日期范围: {combined_df['交易日期'].min()} to {combined_df['交易日期'].max()}")

        opportunities_for_stock = analyze_stock_for_sideways_opportunity(combined_df.copy(), stock_code)
        if opportunities_for_stock:
            print(f"  > {stock_code} 发现 {len(opportunities_for_stock)} 个买入机会:")
            for opp in opportunities_for_stock:
                print(f"    - 日期: {opp['buy_date']}, 价格: {opp['buy_price']}, 动态波动阈值: {opp['dynamic_band_threshold']}")
            
            # --- Save individual stock's opportunities to its own file ---
            stock_opp_df = pd.DataFrame(opportunities_for_stock)
            individual_output_path = os.path.join(output_dir, f"{stock_code}.csv")
            stock_opp_df.to_csv(individual_output_path, index=False, encoding='utf-8-sig')
            print(f"    -> 明细已保存至: {individual_output_path}")

            all_opportunities.extend(opportunities_for_stock)

    print(f"\n扫描完成。总共发现 {len(all_opportunities)} 个潜在机会。")

    if all_opportunities:
        summary_df = pd.DataFrame(all_opportunities)
        summary_filename = f"summary_sideways_opportunities_{analysis_start_date.year}-{end_year}_{args.strategy_name}.csv"
        summary_output_filepath = os.path.join("../../results/", summary_filename)
        
        summary_df.to_csv(summary_output_filepath, index=False, encoding='utf-8-sig')
        print(f"结果摘要已保存至: {summary_output_filepath}")
    else:
        print("在指定日期范围内未发现符合条件的股票。")

if __name__ == '__main__':
    main()
