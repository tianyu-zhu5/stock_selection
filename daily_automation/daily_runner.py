import os
import sys
import pandas as pd
import requests
from datetime import datetime, timedelta
import argparse

# 将项目根目录添加到Python路径
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# 引入我们现有的模块
try:
    from daily_automation import daily_update
    from stock_selection.volume_shrink.volume_shrink_selector import parse_thresholds, get_stock_category, is_st_stock
except ImportError as e:
    print(f"错误: 无法导入必要的模块，请确保 daily_update.py 和 volume_shrink_after_spike_selector.py 在正确的路径下: {e}")
    exit()

# --- 全局配置 ---

SERVERCHAN_KEYS_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..' , 'configs', 'serverchan_keys.txt'))

def get_serverchan_keys(filepath=SERVERCHAN_KEYS_FILE):
    """
    从文件中读取所有Server酱的SendKey。
    每个key占用文件的一行，格式为 "人名,SendKey"。
    """
    keys = []
    if not os.path.exists(filepath):
        print(f"[警告] Server酱 Key 文件未找到: {filepath}，将不会发送通知。")
        return keys
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'): # 忽略空行和注释行
                    parts = line.split(',')
                    if len(parts) == 2:
                        key = parts[1].strip()
                        if key:
                            keys.append(key)
                    else:
                        print(f"[警告] 无效的Server酱 Key 文件行格式 (预期: '人名,SendKey'): {line}")
    except Exception as e:
        print(f"[错误] 读取Server酱 Key 文件失败: {e}")
    return keys

# !!!重要!!!
# 建议通过环境变量配置Server酱的SendKey，以保护您的密钥安全。
# 在终端中设置: export SERVERCHAN_SENDKEY='您的Key'
# 或者，您也可以取消下面一行的注释，并直接在此处填入您的Key进行临时测试。
# SERVERCHAN_SENDKEY = os.environ.get("SERVERCHAN_SENDKEY", "") 
# lihaihua token：SCT296201TwJdgPrAOs1oA4irsCPpMrZzf
# zhutianyu token：SCT296139TPkLSXRoAGOKHn6mqFuZ4gyK0
# fengyunxuan token：SCT296223TXMD6mU6l9KVaB4w65kWLNugI
# fudi token：SCT296230T0Dy21QuZCWVvsC0pxxYusEUx
# hukannan token：SCT296233TsyqEdTMfx6kZXJw3UQo8t12J
# lipeiyi token：SCT296237TmsyZnMnAHiGEDkveo0e0i0kQ
# SERVERCHAN_SENDKEY = "SCT296139TPkLSXRoAGOKHn6mqFuZ4gyK0" # <--- 临时测试时取消此行注释

# 策略参数 (可以根据您的偏好调整)
STRATEGY_PARAMS = {
    "buy_day_offset": 1,         # C日后几天买入
    "holding_period": 5,         # 预设的持股天数 (用于日志，实际交易由您决定)
    "lookforward_days_for_c": 5, # 寻找C日的最大天数范围
    "turnover_drop_factor": 0.3, # C日换手率相对于A日换手率的下降因子
}

# 构造数据目录的绝对路径，确保在任何工作目录下都能正确访问
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROCESSED_DATA_DIR = os.path.join(_CURRENT_DIR, "..", "data", "processed")

# --- 通知功能 ---

def send_wechat_notification(title, message, send_keys):
    """
    通过Server酱向多个接收人发送微信通知。
    send_keys 应该是一个包含所有SendKey的列表。
    """
    if not send_keys:
        print("[通知] Server酱 SendKey 未配置，结果将只打印在控制台。")
        print(f"标题: {title}\n内容:\n{message}")
        return

    for send_key in send_keys:
        url = f"https://sctapi.ftqq.com/{send_key}.send"
        payload = {
            'title': title,
            'desp': message
        }
        try:
            response = requests.post(url, data=payload)
            if response.json().get("code") == 0:
                print(f"[通知] 微信通知发送成功 (Key: {send_key[:8]}...)！")
            else:
                print(f"[通知错误] 发送失败 (Key: {send_key[:8]}...): {response.text}")
        except Exception as e:
            print(f"[通知错误] 请求异常 (Key: {send_key[:8]}...): {e}")

# --- 核心选股逻辑 ---

def scan_stock_for_buy_signals(df, stock_code_with_prefix, thresholds, params):
    """
    (修改自 volume_shrink_after_spike_selector.py)
    扫描单个股票的数据，找出所有满足A-C形态的事件，并返回一个包含潜在买入信息的列表。
    """
    signals = []
    try:
        if df.empty or is_st_stock(df.iloc[0]['股票名称']):
            return signals

        df['交易日期'] = pd.to_datetime(df['交易日期'])
        df = df.sort_values(by='交易日期').reset_index(drop=True)

        if len(df) < 25:
            return signals

        df['pct_change'] = df['涨跌幅']

        exchange, board = get_stock_category(stock_code_with_prefix)
        threshold = thresholds.get((exchange, board))

        if threshold is None:
            return signals

        for i in range(5, len(df)):
            # 条件1: 涨幅超过阈值 (A日)
            if not (df.loc[i, 'pct_change'] > threshold):
                continue

            # 条件: 市盈率为负则跳过
            pe_ratio = pd.to_numeric(df.loc[i, '市盈率TTM'], errors='coerce')
            if pd.notna(pe_ratio) and pe_ratio < 0:
                continue

            # 条件2: 过去3个交易日内首次达标
            if not all(df.loc[j, 'pct_change'] <= threshold for j in range(i - 3, i)):
                continue

            # 条件: a日后两个交易日累计涨幅不超过3%
            if i + 2 >= len(df) or (df.loc[i+1, 'pct_change'] + df.loc[i+2, 'pct_change']) > 0.03:
                continue

            # 条件3: 寻找换手率下降的交易日c
            turnover_a = df.loc[i, '换手率']
            for j in range(i + 1, min(len(df), i + 1 + params['lookforward_days_for_c'])):
                if df.loc[j, '换手率'] <= (turnover_a * params['turnover_drop_factor']):
                    if df.loc[j, 'pct_change'] >= threshold: # C日不能是涨停日
                        continue
                    
                    day_c_index = j
                    # 找到了符合条件的A-C组合，计算买入日期
                    buy_day_index = day_c_index + params['buy_day_offset']
                    if buy_day_index < len(df):
                        signal = {
                            '股票代码': stock_code_with_prefix,
                            '股票名称': df.loc[i, '股票名称'],
                            'A日': df.loc[i, '交易日期'].strftime('%Y-%m-%d'),
                            'C日': df.loc[day_c_index, '交易日期'].strftime('%Y-%m-%d'),
                            '买入日期': df.loc[buy_day_index, '交易日期'].strftime('%Y-%m-%d')
                        }
                        signals.append(signal)
                    break # 找到第一个C日即可
        
    except Exception as e:
        print(f"  [错误] 处理 {stock_code_with_prefix} 时发生异常: {e}")
    
    return signals

def find_todays_opportunities(run_date): # 接收运行日期参数
    """
    遍历所有处理过的数据，找出今天应该买入的股票。
    """
    print("开始扫描今日的买入机会...")
    today_str = run_date.strftime('%Y-%m-%d') # 使用传入的运行日期
    # 为了能找到昨天的C日，我们需要至少回溯一段数据
    # 例如，A日(1) + C日寻找期(5) + 买入偏移(1) + 安全边际(15) ~= 22个交易日，大约1个月
    # 我们这里选择从传入日期的上个月的第一天开始加载数据
    # 将 start_load_date 转换为 pandas 的 Timestamp 类型，以兼容 DataFrame 中的 datetime64[ns] 类型
    start_load_date = pd.Timestamp((run_date - timedelta(days=45)).replace(day=1)) 
    
    thresholds = parse_thresholds()
    if not thresholds:
        print("[错误] 无法加载涨幅阈值配置，程序终止。")
        return []

    all_stocks = set()
    for root, _, files in os.walk(PROCESSED_DATA_DIR):
        for file in files:
            if file.endswith(".csv"):
                all_stocks.add(file)

    todays_buys = []
    total_stocks = len(all_stocks)
    print(f"发现 {total_stocks} 只股票，开始进行分析...")

    for i, stock_filename in enumerate(sorted(list(all_stocks))):
        stock_code = stock_filename.replace('.csv', '')
        print(f"  [{i+1}/{total_stocks}] 正在分析: {stock_code}", end='\r')

        try:
            # 跨年份加载最近的数据
            list_of_dfs = []
            current_year = datetime.now().year
            
            for year in range(start_load_date.year, current_year + 1):
                exchange, board = get_stock_category(stock_code)
                if exchange == '未知': continue
                
                filepath = os.path.join(PROCESSED_DATA_DIR, f"{year}_data", exchange, board, stock_filename)
                if os.path.exists(filepath):
                    df = pd.read_csv(filepath)
                    df['交易日期'] = pd.to_datetime(df['交易日期'])
                    # 只保留近期数据以提高效率
                    recent_df = df[df['交易日期'] >= start_load_date]
                    if not recent_df.empty:
                        list_of_dfs.append(recent_df)
            
            if not list_of_dfs:
                continue
                
            combined_df = pd.concat(list_of_dfs, ignore_index=True)
            
            # 扫描信号
            signals = scan_stock_for_buy_signals(combined_df, stock_code, thresholds, STRATEGY_PARAMS)
            
            # 检查是否有今天的买入信号
            for signal in signals:
                # 修改过滤条件：查找 C日 等于今天日期的信号
                if signal['C日'] == today_str:
                    todays_buys.append(signal)
                    print(f"\n  >>> 发现机会: {signal['股票名称']} ({signal['股票代码']})")

        except Exception as e:
            print(f"\n  [错误] 分析 {stock_code} 时失败: {e}")

    print("\n扫描完成。")
    return todays_buys

# --- 主流程 ---

def main():
    """
    自动化每日工作流主函数。
    """
    parser = argparse.ArgumentParser(description="每日自动更新股票数据，筛选买入机会并发送通知。")
    parser.add_argument('--no-notify', action='store_true', help="如果设置此项，则不发送微信通知，只在控制台打印结果。")
    parser.add_argument('--date', type=str, help="指定运行的日期 (格式: YYYY-MM-DD)。如果未指定，则默认为当前日期。")
    args = parser.parse_args()

    # 根据传入的日期参数设置当前运行日期
    if args.date:
        try:
            run_date = datetime.strptime(args.date, '%Y-%m-%d').date()
        except ValueError:
            print(f"错误: 无效的日期格式 '{args.date}'。请使用 YYYY-MM-DD 格式。")
            return
    else:
        run_date = datetime.now().date()

    # --- 步骤 1: 更新数据 ---
    print("--- 步骤 1: 开始执行每日数据更新 ---")

    # 检查是否需要跳过数据更新
    skip_update = False
    try:
        # 改进：获取股票列表最后一个股票的数据日期来判断是否需要更新
        # 构造 daily_update.RAW_DATA_DIR 的绝对路径
        raw_data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), daily_update.RAW_DATA_DIR))
        
        all_stock_files = []
        if os.path.exists(raw_data_dir):
            for root, _, files in os.walk(raw_data_dir):
                for file in files:
                    if file.endswith(".csv"):
                        all_stock_files.append(os.path.join(root, file))

        if not all_stock_files:
            print(f"警告: 在 {raw_data_dir} 中未找到任何原始数据文件，将执行完整数据更新。")
            # skip_update 保持 False
        else:
            all_stock_files.sort()
            # 获取最后一个文件来检查日期
            last_stock_filepath = all_stock_files[-1]
            
            existing_df = pd.read_csv(last_stock_filepath, encoding='utf-8', low_memory=False)
            if not existing_df.empty and '交易日期' in existing_df.columns:
                latest_local_date_str = existing_df['交易日期'].max()
                latest_local_date = pd.to_datetime(latest_local_date_str).date()
                
                if latest_local_date >= run_date:
                    print(f"检测到最后一个股票文件 {os.path.basename(last_stock_filepath)} 的最新数据日期为 {latest_local_date}，已是最新，跳过数据更新。")
                    skip_update = True
                else:
                    # 这个打印信息对于调试可能有用
                    print(f"检测到最后一个股票文件 {os.path.basename(last_stock_filepath)} 的最新数据日期为 {latest_local_date}，数据不是最新的，将执行更新。")
            else:
                 print(f"警告: 文件 {os.path.basename(last_stock_filepath)} 为空或格式不正确，将执行完整数据更新。")

    except Exception as e:
        print(f"检查最新数据日期时发生错误: {e}，将执行完整数据更新。")
        skip_update = False

    if not skip_update:
        try:
            daily_update.main()
        except Exception as e:
            print(f"数据更新失败: {e}")
            if not args.no_notify:
                all_send_keys = get_serverchan_keys()
                if not all_send_keys:
                    print("[警告] 未找到任何Server酱 SendKey，将不会发送微信通知。")
                send_wechat_notification("每日选股任务失败", f"数据更新(daily_update.py)步骤出错: {e}", all_send_keys)
            return # 如果数据更新失败，则不继续执行

    # --- 步骤 2: 筛选股票 ---
    print("\n--- 步骤 2: 开始筛选今日待买入股票 ---")
    opportunities = find_todays_opportunities(run_date) # 传入运行日期

    # --- 步骤 3: 发送结果 ---
    print("\n--- 步骤 3: 准备发送通知 ---")
    
    title = f"每日选股提醒 {run_date.strftime('%Y-%m-%d')}"
    message = ""

    if opportunities:
        print(f"发现 {len(opportunities)} 个符合条件的买入机会。")
        message += "今日关注的潜在买入机会:\n\n"
        for opp in opportunities:
            # Markdown 格式，在微信中显示更美观
            message += f"- **{opp['股票名称']} ({opp['股票代码']})**\n"
            message += f"  - A日 (大涨日): {opp['A日']}\n"
            message += f"  - C日 (缩量日): {opp['C日']}\n\n"
    else:
        print("今日未发现符合条件的买入机会。")
        message = "今日未发现符合'放量上涨后缩量'模型的股票机会。"

    if not args.no_notify:
        all_send_keys = get_serverchan_keys()
        if not all_send_keys:
            print("[警告] 未找到任何Server酱 SendKey，将不会发送微信通知。")
        send_wechat_notification(title, message, all_send_keys)
    else:
        print("[通知] 已通过命令行禁用微信通知功能。最终结果如下：")
        print(f"标题: {title}\n内容:\n{message}")

    print("\n每日自动化流程执行完毕！")


if __name__ == "__main__":
    main()
