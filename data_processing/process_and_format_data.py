import os
import pandas as pd
import shutil # Added for clearing old data

def get_stock_category(stock_code):
    """
    根据股票代码返回对应的交易所和板块目录名。
    """
    print(stock_code)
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

def process_and_format_single_stock(source_filepath, year_destination_dir, year):
    """
    读取单个原始股票CSV文件，进行筛选、排序、格式化，并保存到目标位置。
    year_destination_dir 是 'data/processed/YYYY_data/'
    """
    stock_code_with_prefix = os.path.splitext(os.path.basename(source_filepath))[0]
    exchange_dir, board_dir = get_stock_category(stock_code_with_prefix)
    destination_dir = os.path.join(year_destination_dir, exchange_dir, board_dir)
    destination_filepath = os.path.join(destination_dir, os.path.basename(source_filepath))

    try:
        # 1. 读取和筛选 (来自 process_data.py)
        df = pd.read_csv(source_filepath, encoding='utf-8')

        # 注意：这里假设原始数据的日期列是 '交易日期'
        df['日期'] = pd.to_datetime(df['交易日期'])
        start_date = pd.to_datetime(f'{year}-01-01')
        end_date = pd.to_datetime(f'{year}-12-31')
        df_filtered = df[(df['日期'] >= start_date) & (df['日期'] <= end_date)]
        df_processed = df_filtered.sort_values(by='日期').reset_index(drop=True)

        if df_processed.empty:
            print(f"文件 {os.path.basename(source_filepath)} 在 {year}-01-01 到 {year}-12-31 之间无数据，已跳过。")
            return

        # 2. 格式化 (来自 format_data.py)
        cols_to_million = ['成交量', '成交额']
        cols_to_hundred_million = ['流通市值', '总市值']

        for col in cols_to_million:
            if col in df_processed.columns:
                df_processed[col] = df_processed[col] / 1_000_000
        
        for col in cols_to_hundred_million:
            if col in df_processed.columns:
                df_processed[col] = df_processed[col] / 100_000_000

        numeric_cols = df_processed.select_dtypes(include=['number']).columns.tolist()

        if '换手率' in df_processed.columns:
            df_processed['换手率'] = (df_processed['换手率'].round(4) * 100).round(4)
            if '换手率' in numeric_cols:
                numeric_cols.remove('换手率')
        
        # 处理振幅列
        if '振幅' in df_processed.columns:
            df_processed['振幅'] = (df_processed['振幅'].round(4) * 100).round(4)
            if '振幅' in numeric_cols:
                numeric_cols.remove('振幅')

        for col in numeric_cols:
            df_processed[col] = df_processed[col].round(2)

        # 3. 保存
        os.makedirs(os.path.dirname(destination_filepath), exist_ok=True)
        df_processed.to_csv(destination_filepath, index=False, encoding='utf-8')
        
        print(f"成功处理并格式化文件: {os.path.basename(source_filepath)} -> {destination_filepath}")

    except FileNotFoundError:
        print(f"错误: 文件未找到 - {source_filepath}")
    except KeyError as e:
        print(f"错误: 文件 {os.path.basename(source_filepath)} 中未找到列：{e}。请检查CSV文件头部。")
    except Exception as e:
        print(f"处理文件 {os.path.basename(source_filepath)} 时发生错误: {e}")

def process_all_data(source_base_dir, processed_base_data_path, years):
    """
    遍历源目录，处理并格式化每个CSV文件，然后根据股票类别保存到目标目录。
    """
    print(f"开始一体化处理目录: {source_base_dir}")
    for year in years:
        year_destination_dir = os.path.join(processed_base_data_path, f'{year}_data')
        print(f"正在处理 {year} 年数据到 {year_destination_dir}")
        # 清空目标文件夹以避免旧数据干扰
        if os.path.exists(year_destination_dir):
            shutil.rmtree(year_destination_dir)
        os.makedirs(year_destination_dir, exist_ok=True)

        for root, _, files in os.walk(source_base_dir):
            for file in files:
                if file.endswith(".csv"):
                    source_filepath = os.path.join(root, file)
                    process_and_format_single_stock(source_filepath, year_destination_dir, year)
    print("所有文件处理完成。")

if __name__ == "__main__":
    original_data_path = "../data/raw/original_data/"
    processed_base_data_path = "../data/processed/"

    # years_to_process = [2020, 2021, 2022, 2023, 2024, 2025]
    years_to_process = [2025]
    process_all_data(original_data_path, processed_base_data_path, years_to_process)
