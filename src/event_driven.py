# 事件驱动回测引擎 - 用于精细验证
import pandas as pd
import numpy as np
from config import Config
from .backtester import BaseBacktester
from .utils import get_limit_ratio, calculate_metrics, ERROR_MARGIN

class EventDrivenBacktester(BaseBacktester):
    """
    事件驱动回测引擎
    
    特点：
    - 逐笔事件处理，精确模拟真实交易
    - 支持复杂的止损止盈、涨跌停限制、停牌处理
    - 用于三阶段测试的第二阶段验证
    - 适合实盘前的精细验证
    """
    
    def __init__(self, initial_capital=None, transaction_fee=None, slippage=None):
        super().__init__(initial_capital, transaction_fee, slippage)
        self.version = 'event_driven'
    
    def run_backtest(self, df, strategy=None, signal_column='signal', stop_loss_pct=0.0, take_profit_pct=0.0, 
                     is_st_stock=False, stock_symbol=None):
        """
        执行事件驱动回测（统一接口）
        
        :param df: 包含价格数据的DataFrame
        :param strategy: 策略对象（可选，包含generate_events方法，如果为None则使用signal_column）
        :param signal_column: 信号列名（当strategy为None时使用）
        :param stop_loss_pct: 止损比例
        :param take_profit_pct: 止盈比例
        :param is_st_stock: 是否为ST股票
        :param stock_symbol: 股票代码
        :return: 统一格式的回测结果字典
        """
        df = df.copy()
        
        # 计算涨跌停价格
        limit_ratio = self._get_limit_ratio(is_st_stock, stock_symbol)
        df['prev_close'] = df['close'].shift(1)
        df['limit_up'] = df['prev_close'] * (1 + limit_ratio)
        df['limit_down'] = df['prev_close'] * (1 - limit_ratio)
        
        # 生成事件（支持两种模式）
        if strategy is not None:
            # 事件驱动模式：使用策略对象生成事件
            events = strategy.generate_events(df)
        else:
            # 信号驱动模式：从信号列生成事件（与其他回测引擎一致）
            events = self._signals_to_events(df, signal_column)
        
        # 初始化状态
        cash = self.initial_capital
        position = 0
        entry_price = 0
        portfolio_value = []
        trade_log = []
        
        # 初始化结果列
        df['cash'] = float(self.initial_capital)
        df['position'] = 0.0
        df['trade_executed'] = 0
        
        # 按事件时间排序
        events = sorted(events, key=lambda x: x['timestamp'])
        
        # 处理事件
        for i in range(len(df)):
            date = df.index[i]
            close_price = df['close'].iloc[i]
            
            # 更新状态
            total_value = cash + position * close_price
            portfolio_value.append(total_value)
            df.loc[date, 'cash'] = cash
            df.loc[date, 'position'] = position
            
            # 检查停牌
            if 'volume' in df.columns and df['volume'].iloc[i] == 0:
                continue
            
            # 处理当日事件
            day_events = [e for e in events if e['timestamp'] == date]
            
            for event in day_events:
                event_type = event['type']
                
                if event_type == 'BUY':
                    # 买入事件
                    if position == 0:
                        price = min(close_price * (1 + self.slippage), df['limit_up'].iloc[i])
                        max_shares = int(cash // (price * (1 + self.transaction_fee)))
                        if max_shares > 0:
                            cost = max_shares * price * (1 + self.transaction_fee)
                            cash -= cost
                            position = max_shares
                            entry_price = price
                            trade_log.append({
                                'date': date,
                                'type': 'buy',
                                'price': price,
                                'shares': max_shares,
                                'cash': cash,
                                'reason': event.get('reason', '策略信号')
                            })
                            df.loc[date, 'trade_executed'] = 1
                
                elif event_type == 'SELL':
                    # 卖出事件
                    if position > 0:
                        price = max(close_price * (1 - self.slippage), df['limit_down'].iloc[i])
                        revenue = position * price * (1 - self.transaction_fee)
                        cash += revenue
                        trade_log.append({
                            'date': date,
                            'type': 'sell',
                            'price': price,
                            'shares': position,
                            'cash': cash,
                            'reason': event.get('reason', '策略信号')
                        })
                        position = 0
                        entry_price = 0
                        df.loc[date, 'trade_executed'] = -1
                
                elif event_type == 'STOP_LOSS':
                    # 止损事件
                    if position > 0 and entry_price > 0:
                        return_pct = (close_price - entry_price) / entry_price
                        if return_pct < -stop_loss_pct:
                            price = max(close_price * (1 - self.slippage), df['limit_down'].iloc[i])
                            revenue = position * price * (1 - self.transaction_fee)
                            cash += revenue
                            trade_log.append({
                                'date': date,
                                'type': 'sell_stop',
                                'price': price,
                                'shares': position,
                                'cash': cash,
                                'reason': f'止损: {return_pct:.2%}'
                            })
                            position = 0
                            entry_price = 0
                
                elif event_type == 'TAKE_PROFIT':
                    # 止盈事件
                    if position > 0 and entry_price > 0:
                        return_pct = (close_price - entry_price) / entry_price
                        if return_pct > take_profit_pct:
                            price = min(close_price * (1 - self.slippage), df['limit_up'].iloc[i])
                            revenue = position * price * (1 - self.transaction_fee)
                            cash += revenue
                            trade_log.append({
                                'date': date,
                                'type': 'sell_take',
                                'price': price,
                                'shares': position,
                                'cash': cash,
                                'reason': f'止盈: {return_pct:.2%}'
                            })
                            position = 0
                            entry_price = 0
        
        # 添加组合价值
        df['portfolio'] = portfolio_value
        
        # 计算指标（使用公共工具函数）
        stats = calculate_metrics(df, self.initial_capital)
        
        return {
            'data': df,
            'trades': pd.DataFrame(trade_log),
            'stats': stats,
            'version': self.version
        }
    
    def _get_limit_ratio(self, is_st_stock, stock_symbol):
        """获取涨跌幅限制比例（调用公共工具函数）"""
        return get_limit_ratio(is_st_stock, stock_symbol)
    
    def _signals_to_events(self, df, signal_column='signal'):
        """
        将信号列转换为事件列表
        
        :param df: 包含信号列的DataFrame
        :param signal_column: 信号列名
        :return: 事件列表
        """
        events = []
        
        for i in range(len(df)):
            date = df.index[i]
            signal = df[signal_column].iloc[i]
            
            if signal == 1:
                events.append({
                    'timestamp': date,
                    'type': 'BUY',
                    'reason': '策略信号'
                })
            elif signal == -1:
                events.append({
                    'timestamp': date,
                    'type': 'SELL',
                    'reason': '策略信号'
                })
        
        return events


class EventDrivenStrategy:
    """事件驱动策略基类"""
    
    def __init__(self, config):
        self.config = config
    
    def generate_events(self, df):
        """
        生成事件列表（复用 strategies.py 中的策略）
        
        :param df: 价格数据
        :return: 事件列表，每个事件包含 {'timestamp', 'type', 'reason'}
        """
        events = []
        strategy_type = self.config.get('strategy_type', 'dual_ma')
        
        if strategy_type == 'dual_ma':
            # 复用 DualMAStrategy
            from .strategies import DualMAStrategy
            strategy = DualMAStrategy(
                short_window=self.config.get('short_window', 5),
                long_window=self.config.get('long_window', 20)
            )
            df_with_signal = strategy.calculate_signals(df)
            events = self._signals_to_events(df_with_signal, '金叉买入', '死叉卖出')
        
        elif strategy_type == 'bollinger':
            # 复用 BollingerBandStrategy
            from .strategies import BollingerBandStrategy
            strategy = BollingerBandStrategy(
                window=self.config.get('window', 20),
                std_dev=self.config.get('std_dev', 2.0)
            )
            df_with_signal = strategy.calculate_signals(df)
            events = self._signals_to_events(df_with_signal, '下轨突破买入', '上轨突破卖出')
        
        return events
    
    def _signals_to_events(self, df_with_signal, buy_reason='买入信号', sell_reason='卖出信号'):
        """
        将信号 DataFrame 转换为事件列表
        
        :param df_with_signal: 包含 signal 列的 DataFrame
        :param buy_reason: 买入事件的原因描述
        :param sell_reason: 卖出事件的原因描述
        :return: 事件列表
        """
        events = []
        
        for date, row in df_with_signal.iterrows():
            signal = row['signal']
            if signal == 1:
                events.append({
                    'timestamp': date,
                    'type': 'BUY',
                    'reason': buy_reason
                })
            elif signal == -1:
                events.append({
                    'timestamp': date,
                    'type': 'SELL',
                    'reason': sell_reason
                })
        
        return events