import tushare as ts
from datetime import datetime

# --- 配置 ---
# 请确保这里填入了你自己的 Tushare token
# 强烈建议将token存储在环境变量或配置文件中，而不是硬编码
TUSHARE_TOKEN = "bb7e3432c4bd927801d4373a2e4e337e62cdb32345bd54e470d997f5"
STOCK_CODE_TO_CHECK = "000001.SZ"  # 以平安银行为例
DATE_TO_CHECK = "20250916"       # YYYYMMDD 格式的日期

# --- 主逻辑 ---

def check_single_day_data(token, ts_code, trade_date):
    """
    连接Tushare并获取指定股票在特定一天的数据。
    """
    print(f"正在初始化Tushare API...")
    try:
        ts.set_token(token)
        pro = ts.pro_api()
        print("API初始化成功。")
    except Exception as e:
        print(f"[错误] Tushare API初始化失败: {e}")
        return

    print(f"\n正在尝试获取股票 {ts_code} 在日期 {trade_date} 的日线行情数据...")

    try:
        df = pro.daily(ts_code=ts_code, start_date=trade_date, end_date=trade_date)
        
        if not df.empty:
            print("\n" + "="*50)
            print(f"  成功获取到 {ts_code} 在 {trade_date} 的数据！")
            print("="*50)
            print("数据详情:")
            print(df.to_string())
        else:
            print("\n" + "*"*50)
            print(f"  未能获取到 {ts_code} 在 {trade_date} 的数据。")
            print("  可能的原因包括：")
            print("  1. 今天不是交易日。")
            print(f"  2. 当前时间点 ({datetime.now().strftime('%H:%M:%S')}) Tushare的数据库尚未更新当日数据 (通常在下午4点后)。")
            print("  3. Tushare接口可能存在延迟。")
            print("*"*50)

    except Exception as e:
        print(f"\n[API错误] 在获取数据时发生异常: {e}")
        print("请检查你的网络连接或Tushare token是否有效。")

if __name__ == "__main__":
    if not TUSHARE_TOKEN:
        print("[错误] 请在脚本中设置您的 TUSHARE_TOKEN。")
    else:
        check_single_day_data(TUSHARE_TOKEN, STOCK_CODE_TO_CHECK, DATE_TO_CHECK)
