# 股票筛选项目

## 项目简介

本项目旨在从大量的A股历史日K数据中，根据预设的条件筛选出符合特定模式的股票事件，并将结果进行整理和输出。项目还提供了数据预处理、编码修复和通达信公式生成等辅助功能。

## 目录结构

```
. # 项目根目录
├── analysis_tools/         # 分析工具
│   ├── candlestick_viewer.py # 蜡烛图查看器 (Tkinter GUI)
│   ├── generate_charts.py    # 从筛选结果生成蜡烛图
│   └── strategy_tester.py    # 用于回测不同选股策略的工具
├── charts/                 # 脚本生成的图表输出目录
├── configs/                # 配置文件
│   ├── threshold.txt       # 涨幅阈值配置
│   ├── title.txt           # CSV文件所需的列名配置
│   └── tongdaxi.txt        # 核心选股逻辑的通达信公式
├── data_processing/        # 数据处理脚本
│   ├── fix_encoding.py     # 修复CSV文件编码问题
│   ├── process_and_format_data.py # 原始数据处理和格式化
│   └── update_original_data.py    # 从Tushare更新原始数据
├── daily_automation/       # 每日自动化脚本
│   ├── daily_runner.py     # 每日自动运行数据更新、筛选和通知
│   └── daily_update.py     # 每日Tushare数据更新核心逻辑
├── data/                   # 数据文件
│   ├── raw/                # 原始历史K线数据
│   │   └── original_data/  # 包含BJ, SH, SZ子目录及CSV文件
│   └── processed/          # 经过处理和格式化后的数据
│       └── YYYY_data/      # 包含 BJ, SH, SZ 子目录及格式化后的CSV文件 (YYYY为年份)
├── log.log                 # 项目运行日志
├── README.md               # 项目说明文件
├── results/                # 脚本输出结果
│   ├── buying_chance_YYYY-YYYY_strategy_name/ # 放量缩量策略的详细结果
│   ├── sideways_strategy_name_YYYY-YYYY/      # 横盘策略的详细结果
│   ├── chart_history/                         # 图表生成过程中保存的历史数据
│   ├── summary_of_filtered_stocks_YYYY-YYYY_strategy_name.csv # 放量缩量策略汇总结果
│   ├── summary_sideways_opportunities_YYYY-YYYY_sideways_strategy_name.csv # 横盘策略汇总结果
│   ├── strategy_yearly_comparison.csv         # 策略年度对比报告
│   └── strategy_overall_comparison.csv        # 策略总体对比报告
├── run_yearly_analysis.sh  # 运行年度回测的Shell脚本
├── stock_selection/        # 选股算法
│   ├── sideways/           # 横盘选股算法
│   │   └── sideways_selector.py # 横盘选股逻辑
│   ├── volume_shrink/      # 放量缩量选股算法
│   │   └── volume_shrink_selector.py # 放量缩量选股逻辑
│   └── filter_stocks.py    # 通用股票筛选逻辑 (例如, 从指定目录筛选)
```

## 使用说明

### 1. 环境准备

确保您安装了 Python 3 及其依赖库。可以通过 `pip` 安装:

```bash
pip install pandas mplfinance tushare tkinterdnd2-universal
```

### 2. Tushare Token 配置 (daily_automation/daily_update.py)

本项目使用 [Tushare](https://tushare.pro/) 获取股票数据。请访问 Tushare 官网注册并获取您的 API Token。您可以将 Token 配置在 `daily_automation/daily_update.py` 文件中，或者建议通过环境变量配置以保护您的密钥安全。

### 3. 数据准备

原始A股历史日K数据将通过 `daily_automation/daily_update.py` 自动从 Tushare 获取，并存储在 `data/raw/original_data/` 目录下。

### 4. 运行脚本

请按照以下功能分类运行脚本：

#### 4.1. 数据处理 (data_processing/)

*   **`fix_encoding.py`** (可选): 如果您的原始CSV文件存在中文乱码问题，可以运行此脚本进行修复。它会将文件从多种可能的编码转换为UTF-8。
    ```bash
    python3 data_processing/fix_encoding.py
    ```

*   **`update_original_data.py`**: 从 Tushare 更新所有股票的原始数据。这会获取最新的日K数据并追加到 `data/raw/original_data/`。
    ```bash
    python3 data_processing/update_original_data.py
    ```

*   **`process_and_format_data.py`**: 处理 `data/raw/` 中的原始数据，进行筛选、格式化（例如将成交量和成交额转换为百万/亿，换手率转换为百分比），然后保存到 `data/processed/` 目录。通常在批量更新原始数据后运行。
    ```bash
    python3 data_processing/process_and_format_data.py
    ```

#### 4.2. 选股算法 (stock_selection/)

*   **`volume_shrink/volume_shrink_selector.py`**: 这是放量上涨后缩量整理选股策略的核心逻辑。它根据 `configs/threshold.txt` 和 `configs/title.txt` 中定义的规则，从 `data/processed/` 中的数据筛选出符合条件的股票事件。筛选结果将保存在 `results/buying_chance_YYYY-YYYY_strategy_name/` 目录。
    *   **运行所有股票筛选：**
        ```bash
        python3 stock_selection/volume_shrink/volume_shrink_selector.py --start_date 2024-01-01 --end_date 2025-12-31 --strategy_name default_strategy
        ```
    *   **筛选单个股票：**
        ```bash
        python3 stock_selection/volume_shrink/volume_shrink_selector.py --stock_code sz000006 --start_date 2024-01-01 --end_date 2025-12-31
        ```

*   **`sideways/sideways_selector.py`**: 这是横盘震荡选股策略的核心逻辑。它从 `data/processed/` 中的数据筛选出符合横盘条件的股票。筛选结果将保存在 `results/sideways_strategy_name_YYYY-YYYY/` 目录。
    *   **运行所有股票筛选：**
        ```bash
        python3 stock_selection/sideways/sideways_selector.py --start_date 2024-01-01 --end_date 2025-12-31 --strategy_name sideways_default
        ```
    *   **筛选单个股票：**
        ```bash
        python3 stock_selection/sideways/sideways_selector.py --stock_code sh600000 --start_date 2024-01-01 --end_date 2025-12-31
        ```

*   **`filter_stocks.py`**: 一个通用的股票筛选脚本，可以从指定的输入目录中筛选股票数据，并将结果保存到指定的输出目录。例如，您可以从 `results/buying_chance_...` 或 `results/sideways_...` 中进一步筛选。
    *   **示例：**
        ```bash
        python3 stock_selection/filter_stocks.py --input_dir ../results/buying_chance_2025-2025_default_strategy/ --output_dir ../results/my_filtered_selection/
        ```

#### 4.3. 每日自动化 (daily_automation/)

*   **`daily_runner.py`**: 自动化每日数据更新、股票筛选和微信通知。这是每日运行的主要入口点。
    *   **正常运行 (会发送微信通知)：**
        ```bash
        python3 daily_automation/daily_runner.py
        ```
    *   **不发送微信通知 (只在控制台打印)：**
        ```bash
        python3 daily_automation/daily_runner.py --no-notify
        ```
    *   **指定运行日期：**
        ```bash
        python3 daily_automation/daily_runner.py --date 2025-09-15
        ```

#### 4.4. 分析工具 (analysis_tools/)

*   **`candlestick_viewer.py`**: 一个基于 Tkinter 的 GUI 工具，允许您拖放 CSV 文件来查看股票的蜡烛图。此工具不依赖命令行参数。
    ```bash
    python3 analysis_tools/candlestick_viewer.py
    ```

*   **`generate_charts.py`**: 从指定的股票筛选结果目录生成蜡烛图并保存到 `charts/` 目录，同时将历史数据保存到 `results/chart_history/`。
    *   **示例：**
        ```bash
        python3 analysis_tools/generate_charts.py --input_dir ../results/sideways_default_2025-2025/
        ```

*   **`strategy_tester.py`**: 运行多个预定义的选股策略进行回测，并生成年度和总体表现对比报告。这些报告将保存在 `results/` 目录下。
    ```bash
    python3 analysis_tools/strategy_tester.py
    ```

*   **`run_yearly_analysis.sh`**: 一个Shell脚本，用于自动化执行 `volume_shrink/volume_shrink_selector.py` 进行年度回测。
    ```bash
    ./run_yearly_analysis.sh
    ```

### 5. 配置文件说明 (configs/)

*   `configs/threshold.txt`: 定义了不同板块股票的涨幅阈值。例如：
    ```
    北交所：涨幅标准20%
    科创板/创业板：涨幅标准15%
    上海主板/深圳主板：涨幅标准7%
    ```
*   `configs/title.txt`: 定义了筛选结果CSV文件中需要保留的列名，多个列名以逗号分隔。例如：
    ```
    股票代码,股票名称,交易日期,开盘价,收盘价,最高价,最低价,涨跌幅,换手率,成交量
    ```
*   `configs/tongdaxi.txt`: 包含了将核心选股逻辑转换成的通达信公式。您可以将其导入通达信软件进行使用。
