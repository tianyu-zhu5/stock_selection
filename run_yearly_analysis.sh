#!/bin/bash

# This script automates running the signal_based_stock_selector.py for each year from 2020 to 2025.

echo "Starting yearly analysis..."

for year in {2020..2025}
do
  start_date="$year-01-01"
  end_date="$year-12-31"

  echo "-----------------------------------------------------"
  echo "Running analysis for $year (from $start_date to $end_date)"
  echo "-----------------------------------------------------"

  python ./stock_selection/volume_shrink/volume_shrink_selector.py --start_date "$start_date" --end_date "$end_date"

  echo "Finished analysis for $year."
done

echo "-----------------------------------------------------"
echo "All yearly analyses completed."
echo "-----------------------------------------------------"
