import os
import pandas as pd
import re
import mplfinance as mpf
import argparse # 导入argparse模块

# 定义目录路径
charts_dir = '../charts'
history_dir = '../results/chart_history'

# 确保输出目录存在
os.makedirs(history_dir, exist_ok=True)
os.makedirs(charts_dir, exist_ok=True)

all_stock_data = []

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="根据股票数据生成蜡烛图。")
    parser.add_argument('--input_dir', type=str, help="指定包含股票CSV文件的输入目录 (例如: ../results/sideways_default_2025-2025/)", default="../results/sideways_default_2025-2025/")
    args = parser.parse_args()

    target_stock_dir = args.input_dir

    for filename in os.listdir(target_stock_dir):
        if filename.endswith('.csv'):
            filepath = os.path.join(target_stock_dir, filename)
            # 从文件名中提取股票代码，例如 sh688265_2025-08-15.csv -> sh688265
            stock_code_match = re.match(r'([a-z]{2}\d{6})_.*\.csv', filename)
            if stock_code_match:
                stock_code = stock_code_match.group(1)
                try:
                    df = pd.read_csv(filepath)
                    df['股票代码'] = stock_code # 添加股票代码列
                    all_stock_data.append(df)
                except Exception as e:
                    print(f"读取文件 {filename} 时出错: {e}")

    if not all_stock_data:
        print("没有找到任何股票数据文件。")
    else:
        # 合并所有股票数据
        combined_df = pd.concat(all_stock_data, ignore_index=True)

        # 将交易日期转换为日期时间格式
        combined_df['交易日期'] = pd.to_datetime(combined_df['交易日期'])

        # 按股票代码和交易日期排序
        combined_df = combined_df.sort_values(by=['股票代码', '交易日期'])

        # 处理每个股票数据并生成图表
        for stock_code, group_df in combined_df.groupby('股票代码'):
            # 保存到history目录
            history_filepath = os.path.join(history_dir, f'{stock_code}.csv')
            group_df.to_csv(history_filepath, index=False)
            print(f"已保存 {stock_code} 的历史数据到 {history_filepath}")

            # 准备mplfinance所需的数据格式
            # 需要将日期设置为索引，并重命名列
            ohlc_df = group_df.set_index('交易日期')
            ohlc_df.index.name = 'Date'
            ohlc_df = ohlc_df[['开盘价', '最高价', '最低价', '收盘价']]
            ohlc_df.columns = ['Open', 'High', 'Low', 'Close']

            # 生成蜡烛图并保存
            chart_filepath = os.path.join(charts_dir, f'{stock_code}_candlestick.png')
            try:
                mpf.plot(ohlc_df, type='candle', style='yahoo', savefig=chart_filepath,
                         title=f'{stock_code} 蜡烛图', ylabel='价格', ylabel_lower='成交量')
                print(f"已为 {stock_code} 生成蜡烛图并保存到 {chart_filepath}")
            except Exception as e:
                print(f"为 {stock_code} 生成蜡烛图时出错: {e}")


