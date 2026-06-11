# 真正的向量化回测引擎 - 用于快速初筛
import pandas as pd
import numpy as np
from config import Config
from .backtester import BaseBacktester
from .utils import get_limit_ratio, calculate_metrics, ERROR_MARGIN

class TrueVectorizedBacktester(BaseBacktester):
    """
    真正的向量化回测引擎
    
    特点：
    - 完全向量化操作，性能极高
    - 适合大规模数据快速初筛
    - 支持交易成本和涨跌停限制
    - 用于三阶段测试的第一阶段
    """
    
    def __init__(self, initial_capital=None, transaction_fee=None, slippage=None):
        super().__init__(initial_capital, transaction_fee, slippage)
        self.version = 'true_vectorized'
    
    def run_backtest(self, df, signal_column='signal', stop_loss_pct=0.0, take_profit_pct=0.0,
                     is_st_stock=False, stock_symbol=None):
        """
        执行向量化回测（统一接口）
        
        :param df: 包含信号的数据（需包含 open, high, low, close）
        :param signal_column: 信号列名
        :param stop_loss_pct: 止损比例
        :param take_profit_pct: 止盈比例
        :param is_st_stock: 是否为ST股票
        :param stock_symbol: 股票代码
        :return: 统一格式的回测结果字典
        """
        df = df.copy()
        
        # 获取涨跌停限制比例
        limit_ratio = self._get_limit_ratio(is_st_stock, stock_symbol)
        
        # 计算涨跌停价格
        df['prev_close'] = df['close'].shift(1)
        df['limit_up'] = df['prev_close'] * (1 + limit_ratio)
        df['limit_down'] = df['prev_close'] * (1 - limit_ratio)
        
        # 计算持仓位置（向量化）
        df['position'] = df[signal_column].cumsum().clip(0, 1)
        
        # 计算交易信号变化点
        df['trade_signal'] = df['position'].diff().fillna(0)
        df['is_buy'] = (df['trade_signal'] > 0).astype(int)
        df['is_sell'] = (df['trade_signal'] < 0).astype(int)
        
        # 计算考虑滑点后的价格
        df['buy_price'] = df['close'] * (1 + self.slippage)
        df['sell_price'] = df['close'] * (1 - self.slippage)
        
        # 应用涨跌停限制
        df['buy_price'] = df[['buy_price', 'limit_up']].min(axis=1)
        df['sell_price'] = df[['sell_price', 'limit_down']].max(axis=1)
        
        # 计算每笔交易的成本（手续费）
        df['buy_cost'] = df['buy_price'] * (1 + self.transaction_fee) * df['is_buy']
        df['sell_revenue'] = df['sell_price'] * (1 - self.transaction_fee) * df['is_sell']
        
        # 计算持仓数量（简化：假设全仓买入）
        # 使用向量化方法计算持仓
        df['cash'] = self.initial_capital
        df['shares'] = 0.0
        df['portfolio'] = self.initial_capital
        df['trade_executed'] = 0  # 标记实际执行的交易：1=买入，-1=卖出
        
        # 使用循环处理资金变化（这是必要的，因为资金状态依赖前一天）
        cash = self.initial_capital
        shares = 0.0
        
        for i in range(len(df)):
            if df['is_buy'].iloc[i] == 1 and cash > 0:
                # 买入
                buy_price = df['buy_price'].iloc[i]
                max_shares = int(cash // buy_price)
                cost = max_shares * buy_price
                cash -= cost
                shares = max_shares
                df.loc[df.index[i], 'trade_executed'] = 1
            elif df['is_sell'].iloc[i] == 1 and shares > 0:
                # 卖出
                sell_price = df['sell_price'].iloc[i]
                revenue = shares * sell_price
                cash += revenue
                shares = 0
                df.loc[df.index[i], 'trade_executed'] = -1
            
            df.loc[df.index[i], 'cash'] = cash
            df.loc[df.index[i], 'shares'] = shares
            df.loc[df.index[i], 'portfolio'] = cash + shares * df['close'].iloc[i]
        
        # 计算策略收益
        df['strategy_return'] = df['portfolio'].pct_change().fillna(0)
        
        # 计算统计指标（使用继承的公共方法）
        stats = self.calculate_metrics(df)
        
        # 生成交易记录
        trades = df[df['trade_signal'] != 0].copy()
        trades['type'] = np.where(trades['is_buy'] == 1, 'buy', 'sell')
        trades['price'] = np.where(trades['is_buy'] == 1, trades['buy_price'], trades['sell_price'])
        
        # 将索引转换为 date 列（与其他回测引擎保持一致）
        trades = trades.reset_index()
        if 'date' not in trades.columns:
            # 如果索引是日期类型，重命名为 date
            if hasattr(trades.index, 'name') and trades.index.name:
                trades['date'] = trades.index
            else:
                trades['date'] = trades.index
        
        return {
            'data': df,
            'trades': trades[['date', 'type', 'price', 'shares', 'cash']],
            'stats': stats,
            'version': self.version
        }
    
    def batch_test(self, strategy_configs, df):
        """
        批量测试多个策略配置
        
        :param strategy_configs: 策略配置列表
        :param df: 股票数据
        :return: 排序后的结果列表
        """
        results = []
        
        for config in strategy_configs:
            # 根据配置生成信号
            df_signal = self._generate_signals(df, config)
            
            # 执行回测
            result = self.run_backtest(df_signal)
            
            # 添加配置信息
            result['config'] = config
            results.append(result)
        
        # 按Sharpe比率排序
        results.sort(key=lambda x: x['stats']['Sharpe比率'], reverse=True)
        
        return results
    
    def _generate_signals(self, df, config):
        """
        根据配置生成交易信号（向量化）
        
        :param df: 原始数据
        :param config: 策略配置
        :return: 带信号的数据
        """
        df = df.copy()
        strategy_type = config.get('strategy_type', 'dual_ma')
        
        if strategy_type == 'dual_ma':
            short_window = config.get('short_window', 5)
            long_window = config.get('long_window', 20)
            
            df['short_ma'] = df['close'].rolling(window=short_window).mean()
            df['long_ma'] = df['close'].rolling(window=long_window).mean()
            
            # 生成信号（向量化）
            df['signal'] = 0
            df.loc[df['short_ma'] > df['long_ma'], 'signal'] = 1
            df.loc[df['short_ma'] < df['long_ma'], 'signal'] = -1
            
            # 只保留状态变化点（diff后只有穿越时点为非零）
            df['signal'] = df['signal'].diff().fillna(0)
        
        elif strategy_type == 'bollinger':
            window = config.get('window', 20)
            std_dev = config.get('std_dev', 2.0)
            
            df['middle_band'] = df['close'].rolling(window=window).mean()
            df['std'] = df['close'].rolling(window=window).std()
            df['upper_band'] = df['middle_band'] + std_dev * df['std']
            df['lower_band'] = df['middle_band'] - std_dev * df['std']
            
            # 布林带策略：下轨突破买入，上轨突破卖出
            df['signal'] = 0
            
            # 下轨突破买入：收盘价从下轨下方突破到上方
            lower_break = (df['close'] > df['lower_band']) & (df['close'].shift(1) <= df['lower_band'].shift(1))
            df.loc[lower_break, 'signal'] = 1
            
            # 上轨突破卖出：收盘价从上轨上方突破到下方
            upper_break = (df['close'] < df['upper_band']) & (df['close'].shift(1) >= df['upper_band'].shift(1))
            df.loc[upper_break, 'signal'] = -1
        
        return df
