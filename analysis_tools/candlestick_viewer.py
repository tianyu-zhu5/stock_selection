import tkinter as tk
from tkinter import messagebox
import pandas as pd
import mplfinance as mpf
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt
from tkinterdnd2 import DND_FILES, TkinterDnD

class CandlestickApp(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title("蜡烛图查看器")
        self.geometry("1200x800")

        self.fig = plt.figure(figsize=(12, 8))
        # 我们需要创建两个子图，一个用于价格，一个用于成交量
        gs = self.fig.add_gridspec(2, 1, height_ratios=[3, 1], hspace=0)
        self.ax = self.fig.add_subplot(gs[0])
        self.ax_vol = self.fig.add_subplot(gs[1], sharex=self.ax)
        
        # 移除主图的x轴标签以避免重叠
        self.ax.tick_params(axis='x', which='both', bottom=False, top=False, labelbottom=False)
        
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas_widget = self.canvas.get_tk_widget()
        self.canvas_widget.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.drop_target_register(DND_FILES)
        self.dnd_bind('<<Drop>>', self.drop)

        self.label = tk.Label(self, text="请将CSV文件拖拽到这里", font=("Arial", 24), fg="grey")
        self.label.place(relx=0.5, rely=0.5, anchor="center")

    def drop(self, event):
        filepath = event.data
        # 在一些系统上，路径可能会被花括号包围
        if filepath.startswith('{') and filepath.endswith('}'):
            filepath = filepath[1:-1]
        
        if filepath.endswith('.csv'):
            if hasattr(self, 'label'):
                self.label.destroy()
                delattr(self, 'label')
            self.plot_candlestick(filepath)
        else:
            messagebox.showerror("错误", "请拖入.csv格式的文件")

    def plot_candlestick(self, filepath):
        try:
            df = pd.read_csv(filepath)

            # 准备数据
            df.rename(columns={
                '交易日期': 'Date',
                '开盘价': 'Open',
                '最高价': 'High',
                '最低价': 'Low',
                '收盘价': 'Close',
                '成交量': 'Volume'
            }, inplace=True)
            
            df['Date'] = pd.to_datetime(df['Date'])
            df.set_index('Date', inplace=True)

            stock_name = df['股票名称'][0]
            stock_code = df['股票代码'][0]

            # 清除旧的图表
            self.ax.clear()
            self.ax_vol.clear()

            # 绘制新的图表
            mpf.plot(df, type='candle', style='charles',
                     ax=self.ax,
                     volume=self.ax_vol)
            
            self.ax.set_title(f'{stock_name} ({stock_code})')
            self.ax.set_ylabel('价格')
            self.ax_vol.set_ylabel('成交量')
            
            # 由于坐标轴被清空，我们需要重新应用此设置
            self.ax.tick_params(axis='x', which='both', bottom=False, top=False, labelbottom=False)

            self.fig.tight_layout()
            self.canvas.draw()

        except Exception as e:
            messagebox.showerror("错误", f"处理文件时出错:\n{e}")

if __name__ == "__main__":
    try:
        import tkinterdnd2
    except ImportError:
        messagebox.showerror("依赖缺失", "tkinterdnd2库未找到。\n请通过 'pip install tkinterdnd2-universal' 命令安装。")
        exit()

    app = CandlestickApp()
    app.mainloop()
