import os
import pandas as pd
import tushare as ts
from datetime import datetime, timedelta
import time
import traceback
from collections import defaultdict

# --- 配置信息 ---
# 获取脚本所在目录的绝对路径
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
# 构造相对于脚本位置的绝对路径，确保路径的稳健性
RAW_DATA_DIR = os.path.join(_CURRENT_DIR, "..", "data", "raw", "original_data")
PROCESSED_DATA_DIR = os.path.join(_CURRENT_DIR, "..", "data", "processed")

BATCH_SIZE = 100 # 定义批量获取的股票数量

# Tushare API Token
def get_tushare_token():
    """获取Tushare的token。"""
    # 强烈建议将token存储在环境变量或配置文件中，而不是硬编码
    token = "bb7e3432c4bd927801d4373a2e4e337e62cdb32345bd54e470d997f5"
    return token

# --- 辅助函数 (来自现有脚本) ---

def ts_code_to_local_filename_prefix(ts_code):
    """将 Tushare 的 ts_code (例如 '000001.SZ') 转换为本地文件名格式 (例如 'sz000001')。"""
    if not isinstance(ts_code, str) or '.' not in ts_code:
        return None
    parts = ts_code.split('.')
    symbol = parts[0]
    exchange_map = {'SH': 'sh', 'SZ': 'sz', 'BJ': 'bj'}
    exchange_prefix = exchange_map.get(parts[1].upper(), '')
    return f"{exchange_prefix}{symbol}"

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
        return 'BJ', '主板'
    return '未知', '未知'

# --- 核心功能函数 ---

def update_raw_data_for_stocks_batch(pro, ts_codes_batch, stock_name_map, today_str, update_start_date_overall):
    """
    为一批股票获取增量原始数据。
    ts_codes_batch: 一个包含股票ts_code的列表。
    stock_name_map: 股票ts_code到名称的映射。
    today_str: 当前日期字符串 (YYYYMMDD)。
    update_start_date_overall: 全局更新开始日期 (YYYYMMDD)。
    """
    all_new_raw_data = []

    if not ts_codes_batch:
        return all_new_raw_data

    # 准备批次内所有股票的最新本地日期，以便确定每个股票的fetch_start_date
    stock_fetch_dates = {}
    for ts_code in ts_codes_batch:
        local_code = ts_code_to_local_filename_prefix(ts_code)
        if not local_code:
            print(f"  [警告] 无法转换ts_code {ts_code}，已跳过。")
            continue

        exchange_suffix = ts_code.split('.')[1]
        raw_stock_dir = os.path.join(RAW_DATA_DIR, exchange_suffix)
        os.makedirs(raw_stock_dir, exist_ok=True)
        filepath = os.path.join(raw_stock_dir, f"{local_code}.csv")

        fetch_start_date = update_start_date_overall # 默认全局更新开始日期

        if os.path.exists(filepath):
            try:
                existing_df = pd.read_csv(filepath, encoding='utf-8', low_memory=False, usecols=['交易日期'])
                if not existing_df.empty:
                    existing_df['交易日期'] = pd.to_datetime(existing_df['交易日期'])
                    latest_date = existing_df['交易日期'].max()
                    # 从现有文件最新日期的后一天开始获取
                    next_day_str = (latest_date + timedelta(days=1)).strftime('%Y%m%d')
                    if next_day_str > fetch_start_date: # 确保不会早于全局更新开始日期
                        fetch_start_date = next_day_str
            except Exception as e:
                print(f"  [错误] 读取现有文件 {filepath} 失败: {e}，将从 {update_start_date_overall} 开始下载。")
        
        # 考虑新股上市日期
        list_date_str = stock_name_map.get(ts_code, {}).get('list_date') # 假设stock_name_map现在也包含list_date
        if list_date_str and list_date_str > fetch_start_date:
            fetch_start_date = list_date_str

        stock_fetch_dates[ts_code] = fetch_start_date

    # 优化：按获取起始日期对股票进行分组，减少Tushare API的数据请求量
    date_to_stocks_map = defaultdict(list)
    for ts_code in ts_codes_batch:
        fetch_start_date = stock_fetch_dates.get(ts_code, '99999999')
        if fetch_start_date <= today_str:
            date_to_stocks_map[fetch_start_date].append(ts_code)

    if not date_to_stocks_map:
        print(f"  批次内所有股票无需更新或数据已是最新。")
        return all_new_raw_data
    
    # 为每个日期分组批量获取数据
    all_daily_dfs = []
    all_daily_basic_dfs = []
    for start_date, ts_codes_group in date_to_stocks_map.items():
        ts_codes_str = ','.join(ts_codes_group)
        print(f"  -> 正在为 {len(ts_codes_group)} 只股票从 {start_date} 开始批量获取数据...")
        try:
            # Tushare daily接口支持批量ts_code
            daily_df_group = pro.daily(ts_code=ts_codes_str, start_date=start_date, end_date=today_str)
            # Tushare daily_basic接口支持批量ts_code
            daily_basic_df_group = pro.daily_basic(ts_code=ts_codes_str, start_date=start_date, end_date=today_str,
                                                   fields='ts_code,trade_date,turnover_rate,total_mv,circ_mv,pe_ttm,ps_ttm,pb') # 增加必要字段

            if not daily_df_group.empty:
                all_daily_dfs.append(daily_df_group)
            if not daily_basic_df_group.empty:
                all_daily_basic_dfs.append(daily_basic_df_group)

        except Exception as e:
            print(f"    [错误] Tushare API批量调用失败 (start_date: {start_date}): {e}")
            continue # 继续处理下一个日期分组
    
    if not all_daily_dfs:
        print("  批次内所有股票在指定期间无日线行情数据。")
        return all_new_raw_data

    daily_df_batch = pd.concat(all_daily_dfs, ignore_index=True)
    daily_basic_df_batch = pd.concat(all_daily_basic_dfs, ignore_index=True)

    # 批量处理和保存数据
    for ts_code in ts_codes_batch: # 使用原始的 ts_codes_batch 来迭代，确保处理所有传入的股票
        stock_name = stock_name_map.get(ts_code, {}).get('name', '未知') # 提取股票名称
        local_code = ts_code_to_local_filename_prefix(ts_code)
        
        # 筛选出当前股票的数据，并使用 .copy() 避免 SettingWithCopyWarning
        df_daily_single = daily_df_batch[daily_df_batch['ts_code'] == ts_code].copy()
        df_basic_single = daily_basic_df_batch[daily_basic_df_batch['ts_code'] == ts_code].copy()

        if df_daily_single.empty:
            continue

        # 合并日线行情和指标数据
        df_daily_single['trade_date'] = df_daily_single['trade_date'].astype(str)
        df_basic_single['trade_date'] = df_basic_single['trade_date'].astype(str)
        merged_df_single = pd.merge(df_daily_single, df_basic_single, on=['ts_code', 'trade_date'], how='left')

        if merged_df_single.empty:
            print(f"警告: {stock_name} ({ts_code}) 日线行情和指标数据合并失败或为空，跳过。")
            continue
        
        # 字段映射和单位转换
        new_data_mapped = pd.DataFrame()
        new_data_mapped['股票代码'] = merged_df_single['ts_code'].apply(ts_code_to_local_filename_prefix)
        new_data_mapped['股票名称'] = stock_name
        new_data_mapped['交易日期'] = pd.to_datetime(merged_df_single['trade_date'])
        new_data_mapped['开盘价'] = merged_df_single['open']
        new_data_mapped['最高价'] = merged_df_single['high']
        new_data_mapped['最低价'] = merged_df_single['low']
        new_data_mapped['收盘价'] = merged_df_single['close']
        new_data_mapped['前复权价'] = merged_df_single['pre_close']
        new_data_mapped['涨跌幅'] = merged_df_single['pct_chg'] / 100
        new_data_mapped['成交量'] = merged_df_single['vol'] * 100
        new_data_mapped['成交额'] = merged_df_single['amount'] * 1000
        new_data_mapped['换手率'] = merged_df_single.get('turnover_rate', pd.NA) / 100
        new_data_mapped['流通市值'] = merged_df_single.get('circ_mv', pd.NA) * 10000
        new_data_mapped['总市值'] = merged_df_single.get('total_mv', pd.NA) * 10000
        new_data_mapped['市盈率TTM'] = merged_df_single.get('pe_ttm', pd.NA)
        new_data_mapped['市销率TTM'] = merged_df_single.get('ps_ttm', pd.NA)
        new_data_mapped['市净率'] = merged_df_single.get('pb', pd.NA)
        new_data_mapped['振幅'] = (merged_df_single['high'] - merged_df_single['low']) / merged_df_single['pre_close'] * 100

        filepath = os.path.join(RAW_DATA_DIR, ts_code.split('.')[1], f"{local_code}.csv")
        existing_df = pd.DataFrame()
        if os.path.exists(filepath):
            existing_df = pd.read_csv(filepath, encoding='utf-8', low_memory=False)
            existing_df['交易日期'] = pd.to_datetime(existing_df['交易日期'])
        
        updated_df = pd.concat([existing_df, new_data_mapped], ignore_index=True)
        updated_df.drop_duplicates(subset=['交易日期'], keep='last', inplace=True)
        updated_df = updated_df.sort_values(by='交易日期').reset_index(drop=True)
        updated_df.to_csv(filepath, index=False, encoding='utf-8')
        
        if not new_data_mapped.empty:
            print(f"  -> 成功更新 {stock_name} ({ts_code}) {len(new_data_mapped)} 条记录到原始文件。")
            all_new_raw_data.append(new_data_mapped) # 收集新数据用于后续处理
    
    return all_new_raw_data

def process_and_append_data(new_raw_df):
    """
    处理新的原始数据，并将其追加到按年/板块分类的已处理文件中。
    """
    if new_raw_df is None or new_raw_df.empty:
        return

    stock_code_with_prefix = new_raw_df['股票代码'].iloc[0]
    
    # 数据格式化 (Raw -> Processed)
    processed_df = new_raw_df.copy()
    processed_df['日期'] = pd.to_datetime(processed_df['交易日期']) # 确保有'日期'列
    
    cols_to_million = ['成交量', '成交额']
    cols_to_hundred_million = ['流通市值', '总市值']

    for col in cols_to_million:
        if col in processed_df.columns:
            processed_df[col] /= 1_000_000
    for col in cols_to_hundred_million:
        if col in processed_df.columns:
            processed_df[col] /= 100_000_000

    if '换手率' in processed_df.columns:
        processed_df['换手率'] = (processed_df['换手率'].astype(float) * 100)
    if '振幅' in processed_df.columns:
        # '振幅' 在原始数据步骤中已是百分比，这里仅做格式化
        processed_df['振幅'] = processed_df['振幅'].astype(float)
        
    numeric_cols = processed_df.select_dtypes(include=['number']).columns
    for col in numeric_cols:
         processed_df[col] = processed_df[col].round(2)

    processed_df['year'] = processed_df['日期'].dt.year

    # 按年份分组，追加到对应的处理文件中
    for year, group in processed_df.groupby('year'):
        exchange_dir, board_dir = get_stock_category(stock_code_with_prefix)
        if exchange_dir == '未知':
            continue
            
        destination_dir = os.path.join(PROCESSED_DATA_DIR, f'{year}_data', exchange_dir, board_dir)
        os.makedirs(destination_dir, exist_ok=True)
        destination_filepath = os.path.join(destination_dir, f"{stock_code_with_prefix}.csv")

        try:
            existing_processed_df = pd.read_csv(destination_filepath, encoding='utf-8')
        except FileNotFoundError:
            existing_processed_df = pd.DataFrame()

        group_to_save = group.drop(columns=['year'])
        
        combined_df = pd.concat([existing_processed_df, group_to_save], ignore_index=True)
        combined_df['交易日期'] = pd.to_datetime(combined_df['交易日期'])
        combined_df.drop_duplicates(subset=['交易日期'], keep='last', inplace=True)
        combined_df = combined_df.sort_values(by='交易日期').reset_index(drop=True)
        
        combined_df.to_csv(destination_filepath, index=False, encoding='utf-8')
        print(f"  -> 成功处理并追加 {len(group_to_save)} 条记录到已处理文件: {destination_filepath}")


def main():
    """主函数，执行每日数据更新流程。"""
    print("开始执行每日股票数据更新流程...")
    
    # 1. 初始化 Tushare API
    token = get_tushare_token()
    if not token:
        print("错误: Tushare token未设置。")
        return
    ts.set_token(token)
    pro = ts.pro_api()
    
    # 2. 获取所有股票列表
    print("正在获取所有A股列表...")
    try:
        # 获取ts_code, name, list_date
        stock_basic_df = pro.stock_basic(exchange='', list_status='L', fields='ts_code,name,list_date')
        stock_name_map = stock_basic_df.set_index('ts_code').to_dict('index') # 存储name和list_date
        all_ts_codes = stock_basic_df['ts_code'].tolist()
        print(f"获取到 {len(all_ts_codes)} 只上市状态的股票。")
    except Exception as e:
        print(f"错误: 获取股票列表失败: {e}")
        return

    today_str = datetime.now().strftime('%Y%m%d')
    # 定义一个全局的更新开始日期，确保批量查询的start_date不会太早
    update_start_date_overall = "20200101" 

    total_stocks = len(all_ts_codes)
    print(f"发现 {total_stocks} 只股票，开始分批更新和处理...")

    for i in range(0, total_stocks, BATCH_SIZE):
        ts_codes_batch = all_ts_codes[i:i + BATCH_SIZE]
        print(f"\n正在处理批次 {i // BATCH_SIZE + 1}/{(total_stocks - 1) // BATCH_SIZE + 1} ({len(ts_codes_batch)}只股票)...")

        try:
            # 步骤 A: 批量更新原始数据文件
            # 传入stock_name_map以便在函数内部获取list_date
            new_raw_data_batch = update_raw_data_for_stocks_batch(pro, ts_codes_batch, stock_name_map, today_str, update_start_date_overall)
            
            # 步骤 B: 处理新数据并追加到处理文件
            for new_raw_df in new_raw_data_batch:
                if new_raw_df is not None and not new_raw_df.empty:
                    process_and_append_data(new_raw_df)
                else:
                    print("  没有新的原始数据需要处理。")

        except Exception as e:
            print(f"  [!!!严重错误!!!] 处理批次 {i // BATCH_SIZE + 1} 时发生意外错误，已跳过。")
            print(f"  错误详情: {e}")
            traceback.print_exc()
        
        time.sleep(1) # 每次批量请求后暂停1秒，避免触发Tushare接口限流

    print("\n所有股票数据更新和处理流程完成！")

if __name__ == "__main__":
    main()
