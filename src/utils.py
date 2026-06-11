# 工具函数模块 - 抽取公共逻辑
import numpy as np
from config import Config

ERROR_MARGIN = 0.0001  # 0.01% 的误差范围，用于涨跌停判断


def get_limit_ratio(is_st_stock: bool, stock_symbol: str) -> float:
    """
    获取涨跌幅限制比例
    
    :param is_st_stock: 是否为ST股票
    :param stock_symbol: 股票代码
    :return: 涨跌幅限制比例
    """
    if is_st_stock:
        return 0.05  # ST股票涨跌幅限制为5%
    elif stock_symbol and (stock_symbol.startswith('300') or stock_symbol.startswith('688')):
        return 0.20  # 创业板(300开头)和科创板(688开头)涨跌幅为20%
    elif stock_symbol and stock_symbol.startswith('8'):
        return 0.30  # 北交所(8开头)涨跌幅为30%
    else:
        return 0.10  # 普通股票涨跌幅为10%


def calculate_metrics(df, initial_capital: float = Config.INITIAL_CAPITAL):
    """
    计算回测指标（公共方法）
    
    :param df: 包含portfolio列的回测结果数据
    :param initial_capital: 初始资金
    :return: 指标字典
    """
    if df is None or len(df) == 0:
        return {
            '初始资金': initial_capital,
            '最终资金': 0,
            '累计收益率': 0,
            '年化收益率': 0,
            '最大回撤': 0,
            'Sharpe比率': 0,
            '胜率': 0,
            '交易天数': 0,
            '策略收益': 0
        }
    
    df['returns'] = df['portfolio'].pct_change().fillna(0)
    
    total_return = (df['portfolio'].iloc[-1] / initial_capital) - 1
    
    days = (df.index[-1] - df.index[0]).days
    annualized_return = (1 + total_return) ** (365 / days) - 1 if days > 0 else total_return
    
    df['max_drawdown'] = (df['portfolio'].cummax() - df['portfolio']) / df['portfolio'].cummax()
    max_drawdown = df['max_drawdown'].max()
    
    # 计算Sharpe比率（假设无风险利率为0）
    std = df['returns'].std()
    sharpe_ratio = (np.sqrt(252) * df['returns'].mean() / std) if std > 1e-6 else 0
    
    # 计算胜率
    win_count = len(df[df['returns'] > 0])
    total_trading_days = len(df[df['returns'] != 0])
    win_rate = win_count / total_trading_days if total_trading_days > 0 else 0
    
    return {
        '初始资金': initial_capital,
        '最终资金': df['portfolio'].iloc[-1],
        '累计收益率': total_return,
        '年化收益率': annualized_return,
        '最大回撤': max_drawdown,
        'Sharpe比率': sharpe_ratio,
        '胜率': win_rate,
        '交易天数': len(df),
        '策略收益': df['portfolio'].iloc[-1] - initial_capital
    }


def calculate_dual_ma_signals(df, short_window: int = 5, long_window: int = 20):
    """
    计算双均线策略信号（向量化）
    
    :param df: 包含close列的价格数据
    :param short_window: 短期均线窗口
    :param long_window: 长期均线窗口
    :return: 添加了信号列的DataFrame
    """
    df = df.copy()
    
    df['short_ma'] = df['close'].rolling(window=short_window).mean()
    df['long_ma'] = df['close'].rolling(window=long_window).mean()
    
    # 生成信号：短期均线>长期均线时持有，否则空仓
    df['signal'] = 0
    df.loc[df['short_ma'] > df['long_ma'], 'signal'] = 1
    df.loc[df['short_ma'] < df['long_ma'], 'signal'] = -1
    
    # 只保留状态变化点（diff后只有穿越时点为非零）
    df['signal'] = df['signal'].diff().fillna(0)
    
    return df


def calculate_bollinger_signals(df, window: int = 20, std_dev: float = 2.0):
    """
    计算布林带策略信号（向量化）
    
    :param df: 包含close列的价格数据
    :param window: 布林带窗口
    :param std_dev: 标准差倍数
    :return: 添加了信号列的DataFrame
    """
    df = df.copy()
    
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


def calculate_limit_prices(df, is_st_stock: bool = False, stock_symbol: str = None):
    """
    计算涨跌停价格
    
    :param df: 包含close列的价格数据
    :param is_st_stock: 是否为ST股票
    :param stock_symbol: 股票代码
    :return: 添加了涨跌停价格列的DataFrame
    """
    df = df.copy()
    limit_ratio = get_limit_ratio(is_st_stock, stock_symbol)
    
    df['prev_close'] = df['close'].shift(1)
    df['limit_up'] = df['prev_close'] * (1 + limit_ratio)
    df['limit_down'] = df['prev_close'] * (1 - limit_ratio)
    
    return df


def format_metrics(stats: dict) -> str:
    """
    格式化指标输出
    
    :param stats: 指标字典
    :return: 格式化的字符串
    """
    return (f"初始资金: {stats['初始资金']:,.2f}\n"
            f"最终资金: {stats['最终资金']:,.2f}\n"
            f"累计收益率: {stats['累计收益率']:.2%}\n"
            f"年化收益率: {stats['年化收益率']:.2%}\n"
            f"最大回撤: {stats['最大回撤']:.2%}\n"
            f"Sharpe比率: {stats['Sharpe比率']:.2f}\n"
            f"胜率: {stats['胜率']:.2%}\n"
            f"交易天数: {stats['交易天数']}\n"
            f"策略收益: {stats['策略收益']:,.2f}")
