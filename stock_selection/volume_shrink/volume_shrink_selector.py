import os
from tracemalloc import start
import pandas as pd
import re
import shutil
import argparse # 导入argparse模块

def parse_thresholds(filepath=None):
    """
    解析 threshold.txt 文件，返回一个包含涨幅阈值的字典。
    键为 (交易所, 板块) 元组，值为浮点数阈值。
    """
    if filepath is None:
        # 动态构建路径，相对于当前脚本文件
        filepath = os.path.abspath(os.path.join(os.path.dirname(__file__), '..' , '..' , 'configs', 'threshold.txt'))
    thresholds = {}
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # BZ：...标准20%
        match = re.search(r'标准(\d+)%', lines[0])
        if match:
            thresholds[('BJ', '主板')] = int(match.group(1)) / 100.0

        # 科创板/创业板：...标准15%
        match = re.search(r'标准(\d+)%', lines[1])
        if match:
            val = int(match.group(1)) / 100.0
            thresholds[('SH', '科创板')] = val
            thresholds[('SZ', '创业板')] = val

        # 上海主板/深圳主板：...标准7%
        match = re.search(r'标准(\d+)%', lines[2])
        if match:
            val = int(match.group(1)) / 100.0
            thresholds[('SH', '主板')] = val
            thresholds[('SZ', '主板')] = val

    except Exception as e:
        print(f"错误: 无法解析阈值文件 {filepath}: {e}")
    return thresholds

def get_required_columns(filepath=None):
    """
    从 title.txt 文件读取所需的列名。
    """
    if filepath is None:
        # 动态构建路径，相对于当前脚本文件
        filepath = os.path.abspath(os.path.join(os.path.dirname(__file__), '..' , '..' , 'configs', 'title.txt'))
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read().strip().split(',')
    except Exception as e:
        print(f"错误: 无法读取标题文件 {filepath}: {e}")
        return []

def is_st_stock(stock_name):
    """
    判断股票是否为ST股票。
    """
    return "ST" in stock_name.upper() or "*ST" in stock_name.upper()

def get_stock_category(stock_code):
    """
    根据股票代码返回对应的交易所和板块目录名。
    """
    # 通过移除下划线来标准化股票代码
    normalized_code = stock_code.replace('_', '')

    # 优先处理带交易所前缀的股票代码 (e.g., sh600000, sz000001, bj430001, bj920001)
    if normalized_code.startswith('sh'):
        code_numeric_part = normalized_code[2:5]
        if code_numeric_part == '688':
            return 'SH', '科创板'
        elif code_numeric_part in ('600', '601', '603', '605'):
            return 'SH', '主板'
    elif normalized_code.startswith('sz'):
        code_numeric_part = normalized_code[2:5]
        if code_numeric_part in ('300', '301', '302'): # 明确300、301、302开头为深圳创业板
            return 'SZ', '创业板'
        elif code_numeric_part in ('000', '001', '002', '003'): # 明确00开头为深圳主板
            return 'SZ', '主板'
    elif normalized_code.startswith('bj'):
        code_numeric_part = normalized_code[2:5] # This would be '430', '830', '920'
        if normalized_code.startswith('bj92') or code_numeric_part[0] in ('4', '8'):
            return 'BJ', '主板'
    
    # 其次处理不带交易所前缀的股票代码 (e.g., 600000, 000001, 430001, 920001)
    # 假设不带前缀的股票代码至少有3位数字
    if len(normalized_code) >= 3:
        code_numeric_prefix = normalized_code[:3]
        if code_numeric_prefix in ('300', '301', '302'):
            return 'SZ', '创业板'
        elif code_numeric_prefix == '688':
            return 'SH', '科创板'
        elif code_numeric_prefix in ('600', '601', '603', '605'):
            return 'SH', '主板'
        elif code_numeric_prefix in ('000', '001', '002', '003'):
            return 'SZ', '主板'
        elif code_numeric_prefix[0] in ('4', '8', '9'): # Covers 4xxxx, 8xxxx, 9xxxx (including 920xxx)
            return 'BJ', '主板'

    return '未知', '未知' # Fallback for unknown codes

def find_target_stocks(df, stock_code_with_prefix, thresholds, required_columns, output_dir, start_date, end_date, strategy_params):
    """
    处理单个股票的合并数据帧，根据规则查找并保存目标数据段。
    """
    try:
        # 增加ST股票过滤
        if not df.empty and is_st_stock(df.loc[0, '股票名称']):
            print(f"跳过ST股票: {df.loc[0, '股票名称']} ({stock_code_with_prefix})")
            return

        df['交易日期'] = pd.to_datetime(df['交易日期'])
        df = df[(df['交易日期'] >= pd.to_datetime(start_date)) & (df['交易日期'] <= pd.to_datetime(end_date))]
        df = df.sort_values(by='交易日期').reset_index(drop=True)

        if len(df) < 25: # 确保有足够的数据进行前后查找
            return

        df['pct_change'] = df['涨跌幅']

        exchange, board = get_stock_category(stock_code_with_prefix)
        category = (exchange, board)
        threshold = thresholds.get(category)
        # print("Start")
        if threshold is None:
            print(f"警告: 未找到 {stock_code_with_prefix} ({category}) 的涨幅阈值，跳过。")
            return
        # print(df)
        # 从第11个交易日开始遍历，确保能回溯10天进行'a日之前十个交易日最高累计涨幅不超过7%'的计算
        for i in range(5, len(df)):
            # 条件1: 涨幅超过阈值
            is_spike = df.loc[i, 'pct_change'] > threshold
            if not is_spike:
                continue

            # 新增条件：过滤掉在A点市盈率为负的公司
            if '市盈率TTM' in df.columns:
                pe_ratio = pd.to_numeric(df.loc[i, '市盈率TTM'], errors='coerce')
                if pd.notna(pe_ratio) and pe_ratio < 0:
                    continue # 如果当前市盈率为负，则跳过这个潜在的A点

            # 新增条件：交易日a日之前十个交易日最高累计涨幅不超过7%
            # max_cumulative_change_before_a = 0.0
            # current_cumulative_sum = 0.0
            # for j in range(i - 5, i):
            #     current_cumulative_sum += df.loc[j, 'pct_change']
            #     if current_cumulative_sum > max_cumulative_change_before_a:
            #         max_cumulative_change_before_a = current_cumulative_sum
            
            # if max_cumulative_change_before_a > 0.07: # 7% 的涨幅
            #     continue # 如果最高累计涨幅超过7%，则跳过当前A交易日

            # 条件2: 过去3个交易日内首次达标
            is_first_spike = all(df.loc[j, 'pct_change'] <= threshold for j in range(i - 3, i))
            if not is_first_spike:
                continue

            # 新增条件：交易日a后面两个交易日，累计涨幅不超过3%
            # 确保有足够的未来数据来计算累计涨幅 (i+2)
            if i + 2 >= len(df):
                continue
            
            # 计算交易日a后两个交易日的累计涨幅
            cumulative_change_after_a = df.loc[i+1, 'pct_change'] + df.loc[i+2, 'pct_change']
            if cumulative_change_after_a > 0.03: # 3% 的涨幅
                continue # 如果累计涨幅超过3%，则跳过当前A交易日

            # 如果满足条件1和2，则进入条件3的查找
            # 确保有足够的未来数据
            if i + 5 >= len(df):
                continue
            
            turnover_a = df.loc[i, '换手率']
            
            # 条件3: 寻找换手率下降的交易日c
            day_c_index = -1
            for j in range(i + 1, min(len(df), i + 1 + strategy_params.lookforward_days_for_c)):
                if df.loc[j, '换手率'] <= (turnover_a * strategy_params.turnover_drop_factor):
                    # 新增条件: 如果交易日C当日涨停，则不认为该交易日C应该被记录
                    if df.loc[j, 'pct_change'] >= threshold:
                        continue  # 跳过当前循环，继续寻找下一个符合条件的C交易日
                    day_c_index = j
                    break
            
            # 条件4: 如果找到c，则提取并保存数据
            if day_c_index != -1:
                # 模拟交易逻辑
                buy_day_index = day_c_index + strategy_params.buy_day_offset
                sell_day_index = buy_day_index + strategy_params.holding_period # C+offset日买入, 持有holding_period个交易日后卖出

                # 确保买入日和卖出日在数据范围内
                if buy_day_index < len(df) and sell_day_index < len(df):
                    # 直接使用开盘价和收盘价进行模拟交易
                    buy_price = df.loc[buy_day_index, '开盘价']
                    sell_price = df.loc[sell_day_index, '收盘价']
                    return_rate = (sell_price - buy_price) / buy_price * 100 if buy_price != 0 else 0

                    date_buy_str = df.loc[buy_day_index, '交易日期'].strftime('%Y-%m-%d')
                    date_sell_str = df.loc[sell_day_index, '交易日期'].strftime('%Y-%m-%d')

                    # 确保数据切片不越界
                    start_index = max(0, i - 5)
                    end_index = min(len(df) - 1, sell_day_index + 2) # 调整结束索引以包含卖出日后的几天，方便观察
                    
                    df_slice = df.iloc[start_index : end_index + 1]
                    
                    # 仅保留指定的列
                    df_final = df_slice[required_columns]
                    
                    date_a_str = df.loc[i, '交易日期'].strftime('%Y-%m-%d')
                    date_c_str = df.loc[day_c_index, '交易日期'].strftime('%Y-%m-%d')
                    output_filename = f"{date_c_str}_{stock_code_with_prefix}.csv"
                    output_filepath = os.path.join(output_dir, output_filename)
                    
                    df_final.to_csv(output_filepath, index=False, encoding='utf-8')
                    print(f"找到符合条件的股票事件: {stock_code_with_prefix} at {date_a_str}, 已保存至 {output_filepath}")
                    return {
                        '股票列表': stock_code_with_prefix,
                        '股票名': df.loc[i, '股票名称'], # 使用实际的股票名称
                        'a交易日日期': date_a_str,
                        'c交易日日期': date_c_str,
                        '买入日期': date_buy_str,
                        '买入价格': round(buy_price, 2),
                        '卖出日期': date_sell_str,
                        '卖出价格': round(sell_price, 2),
                        '收益率%': round(return_rate, 2)
                    }


    except Exception as e:
        print(f"处理文件 {stock_code_with_prefix} 时发生错误: {e}")
    return None # 如果没有找到符合条件的数据，则返回None

def main():
    parser = argparse.ArgumentParser(description="根据特定条件筛选股票数据并生成汇总文件。")
    parser.add_argument('--stock_code', type=str, help="要分析的单个股票代码 (例如: sh600000)。如果未提供，则处理所有股票。", default=None)
    parser.add_argument('--output_dir', type=str, help="指定输出文件存放的目录 (例如: ./results/buying_chance_YYYY-YYYY/)。默认值是基于开始和结束日期动态生成的。", default="")
    parser.add_argument('--start_date', type=str, help="指定回测的开始日期 (格式: YYYY-MM-DD)。默认值是 2024-01-01。", default="2024-01-01")
    parser.add_argument('--end_date', type=str, help="指定回测的结束日期 (格式: YYYY-MM-DD)。默认值是 2025-12-31。", default="2025-12-31")
    parser.add_argument('--strategy_name', type=str, help="为当前策略命名，用于区分输出文件。", default="default_strategy")
    parser.add_argument('--buy_day_offset', type=int, help="C日后几天买入。", default=1)
    parser.add_argument('--holding_period', type=int, help="持股天数。", default=5)
    parser.add_argument('--lookforward_days_for_c', type=int, help="寻找C日的最大天数范围。", default=5)
    parser.add_argument('--turnover_drop_factor', type=float, help="C日换手率相对于A日换手率的下降因子。", default=0.3)
    args = parser.parse_args()

    start_year = args.start_date[:4]
    end_year = args.end_date[:4]

    # 如果用户没有显式指定 output_dir，则根据日期范围设置默认值
    if args.output_dir == "":
        args.output_dir = f"./results/buying_chance_{start_year}-{end_year}_{args.strategy_name}/"
    
    source_base_dir = "../../data/processed/"
    output_dir = args.output_dir # 使用命令行参数指定的输出目录，如果未指定则为默认值
    
    print(f"清空目标文件夹: {output_dir}")
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    thresholds = parse_thresholds()
    required_columns = get_required_columns()
    print(required_columns)
    if not thresholds or not required_columns:
        print("错误: 无法加载配置文件 (threshold.txt 或 title.txt)，程序终止。")
        return

    print("开始处理股票数据...")
    
    all_found_stocks_summary = [] # 用于收集所有符合条件的股票事件的摘要信息

    stock_files_to_process = []
    if args.stock_code: # 如果指定了单个股票代码
        stock_files_to_process.append(f"{args.stock_code}.csv")
    else: # 如果未指定股票代码，则处理所有股票
        print("Discovering all unique stocks...")
        stock_files = set()
        for root, _, files in os.walk(source_base_dir):
            for file in files:
                if file.endswith(".csv"):
                    stock_files.add(file)
        stock_files_to_process = sorted(list(stock_files)) # 排序以保证执行顺序
        print(f"Found {len(stock_files_to_process)} unique stock(s).")

    print(f"Starting data aggregation and processing for {len(stock_files_to_process)} stock(s)...")

    start_year = int(args.start_date[:4])
    end_year = int(args.end_date[:4])
    years_to_process = range(start_year, end_year + 1)
    for stock_filename in stock_files_to_process:
        stock_code_with_prefix = stock_filename.replace('.csv', '')
        
        list_of_dfs = []
        exchange, board = get_stock_category(stock_code_with_prefix)

        if exchange == '未知':
            print(f"Warning: Could not determine category for {stock_code_with_prefix}. Skipping.")
            continue
        
        for year in years_to_process:
            data_dir_for_year = f"{year}_data"
            filepath = os.path.join(source_base_dir, data_dir_for_year, exchange, board, stock_filename)
            
            if os.path.exists(filepath):
                try:
                    temp_df = pd.read_csv(filepath)
                    list_of_dfs.append(temp_df)
                except Exception as e:
                    print(f"Error reading {filepath}: {e}")
        if not list_of_dfs:
            continue # 如果在指定年份范围内未找到该股票的数据，则静默跳过
        
        combined_df = pd.concat(list_of_dfs, ignore_index=True)
        summary_info = find_target_stocks(combined_df, stock_code_with_prefix, thresholds, required_columns, output_dir, args.start_date, args.end_date, args)
        if summary_info:
            all_found_stocks_summary.append(summary_info)

    # 将汇总信息保存到CSV文件
    if all_found_stocks_summary:
        summary_df = pd.DataFrame(all_found_stocks_summary)

        # 按照收益率从低到高排序
        summary_df = summary_df.sort_values(by='收益率%', ascending=True).reset_index(drop=True)

        # 提取开始年份和结束年份
        start_year = args.start_date[:4]
        end_year = args.end_date[:4]

        # 确定汇总文件的目标目录，直接输出到 results 文件夹
        summary_base_dir = "../../results/"
        os.makedirs(summary_base_dir, exist_ok=True) # 确保 results 目录存在

        # 构造汇总文件名
        summary_filename = f"summary_of_filtered_stocks_{start_year}-{end_year}_{args.strategy_name}.csv"
        summary_output_filepath = os.path.join(summary_base_dir, summary_filename)
        
        summary_df.to_csv(summary_output_filepath, index=False, encoding='utf-8')
        print(f"所有符合条件的股票事件摘要已保存至: {summary_output_filepath}")
    elif not args.stock_code: # 只有在处理所有股票但没有找到任何符合条件时才打印此信息
        print("未找到任何符合条件的股票事件。")

    print("所有文件处理完成。")

if __name__ == "__main__":
    main()
