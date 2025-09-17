import os
import subprocess
import pandas as pd
import glob

def run_strategies():
    """
    运行定义好的所有策略，并覆盖2020年到2025年。
    """
    strategies = {
        "original": {"buy_day_offset": 1, "holding_period": 5, "lookforward_days_for_c": 5, "turnover_drop_factor": 0.3},
        "hold_longer": {"buy_day_offset": 1, "holding_period": 10, "lookforward_days_for_c": 5, "turnover_drop_factor": 0.3},
        "buy_later": {"buy_day_offset": 2, "holding_period": 5, "lookforward_days_for_c": 5, "turnover_drop_factor": 0.3},
        "quick_find_c": {"buy_day_offset": 1, "holding_period": 5, "lookforward_days_for_c": 3, "turnover_drop_factor": 0.3},
        "higher_turnover_drop": {"buy_day_offset": 1, "holding_period": 5, "lookforward_days_for_c": 5, "turnover_drop_factor": 0.5},
    }

    years = range(2020, 2026) # 2020 to 2025

    for year in years:
        start_date = f"{year}-01-01"
        end_date = f"{year}-12-31"
        for name, params in strategies.items():
            print(f"--- Running analysis for year {year} with strategy '{name}' ---")
            
            command = [
                "python",
                "../stock_selection/volume_shrink/volume_shrink_selector.py",
                "--start_date", start_date,
                "--end_date", end_date,
                "--strategy_name", name,
                "--buy_day_offset", str(params["buy_day_offset"]),
                "--holding_period", str(params["holding_period"]),
                "--lookforward_days_for_c", str(params["lookforward_days_for_c"]),
                "--turnover_drop_factor", str(params["turnover_drop_factor"])
            ]
            
            try:
                env = os.environ.copy()
                env['PYTHONIOENCODING'] = 'utf-8'
                subprocess.run(command, check=True, capture_output=True, text=True, env=env)
            except subprocess.CalledProcessError as e:
                print(f"Error running strategy '{name}' for year {year}.")
                print(f"Command: {' '.join(command)}")
                print(f"Return code: {e.returncode}")
                print(f"Output:\n{e.stdout}")
                print(f"Error Output:\n{e.stderr}")
                return # Stop execution if any strategy fails
    
    print("--- All strategy tests completed. ---")

def analyze_results():
    """
    分析所有策略运行生成的汇总文件，并生成最终的对比报告。
    """
    print("\n--- Analyzing results... ---")
    summary_files = glob.glob("../results/summary_of_filtered_stocks_*.csv")
    
    all_results = []

    for f in summary_files:
        try:
            df = pd.read_csv(f)
            filename = os.path.basename(f)
            parts = filename.replace("summary_of_filtered_stocks_", "").replace(".csv", "").split("_")
            year_range = parts[0]
            strategy_name = "_".join(parts[1:])

            if not df.empty:
                num_trades = len(df)
                avg_return = df['收益率%'].mean()
                win_rate = (df['收益率%'] > 0).sum() / num_trades if num_trades > 0 else 0
                median_return = df['收益率%'].median()
                std_dev_return = df['收益率%'].std()
            else:
                num_trades = 0
                avg_return = 0
                win_rate = 0
                median_return = 0
                std_dev_return = 0

            all_results.append({
                "strategy_name": strategy_name,
                "year": year_range.split('-')[0],
                "num_trades": num_trades,
                "avg_return_pct": round(avg_return, 2),
                "win_rate_pct": round(win_rate * 100, 2),
                "median_return_pct": round(median_return, 2),
                "std_dev_return": round(std_dev_return, 2),
            })
        except Exception as e:
            print(f"Could not process file {f}: {e}")

    if not all_results:
        print("No summary files found to analyze.")
        return

    results_df = pd.DataFrame(all_results)
    results_df = results_df.sort_values(by=["strategy_name", "year"]).reset_index(drop=True)

    # Calculate overall strategy performance across all years
    overall_summary = []
    for name, group in results_df.groupby("strategy_name"):
        total_trades = group['num_trades'].sum()
        if total_trades > 0:
            # Weighted average of returns by number of trades
            avg_return = (group['avg_return_pct'] * group['num_trades']).sum() / total_trades
            # Weighted average of win rates by number of trades
            avg_win_rate = (group['win_rate_pct'] * group['num_trades']).sum() / total_trades
        else:
            avg_return = 0
            avg_win_rate = 0
            
        overall_summary.append({
            "strategy_name": name,
            "total_trades": total_trades,
            "avg_return_pct_overall": round(avg_return, 2),
            "avg_win_rate_pct_overall": round(avg_win_rate, 2),
        })

    overall_summary_df = pd.DataFrame(overall_summary).sort_values(by="avg_return_pct_overall", ascending=False).reset_index(drop=True)

    output_path_yearly = "../results/strategy_yearly_comparison.csv"
    output_path_overall = "../results/strategy_overall_comparison.csv"

    results_df.to_csv(output_path_yearly, index=False, encoding='utf-8-sig')
    overall_summary_df.to_csv(output_path_overall, index=False, encoding='utf-8-sig')

    print("\n--- Yearly Strategy Comparison ---")
    print(results_df)
    print(f"\nYearly comparison saved to {output_path_yearly}")

    print("\n--- Overall Strategy Comparison ---")
    print(overall_summary_df)
    print(f"\nOverall comparison saved to {output_path_overall}")

if __name__ == "__main__":
    run_strategies()
    analyze_results()
