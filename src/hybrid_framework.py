# 混合回测框架 - 结合向量化和事件驱动
import pandas as pd
import numpy as np
from .true_vectorized import TrueVectorizedBacktester
from .event_driven import EventDrivenBacktester, EventDrivenStrategy
from .logger import backtest_logger

class HybridBacktestFramework:
    """
    混合回测框架
    
    特点：
    - 三阶段测试法：向量化初筛 -> 事件驱动验证 -> 参数敏感性分析
    - 兼顾性能和精度
    - 参考专业量化系统架构设计
    
    适用场景：
    - 个人研究者：快速验证策略思路
    - 中小团队：建立混合架构
    - 实盘策略：必须通过事件驱动验证
    """
    
    def __init__(self, data_manager):
        """
        初始化混合框架
        
        :param data_manager: 数据管理器对象
        """
        self.data = data_manager
        self.vector_engine = TrueVectorizedBacktester()
        self.event_engine = EventDrivenBacktester()
    
    def three_stage_testing(self, strategy_config, symbol=None):
        """
        三阶段测试法
        
        阶段1: 向量化快速回测（初筛）
        阶段2: 事件驱动精细回测（验证）
        阶段3: 参数敏感性分析
        
        :param strategy_config: 策略配置字典
        :param symbol: 股票代码（用于事件驱动阶段的涨跌幅判断）
        :return: 完整测试结果，或None（未通过初筛）
        """
        backtest_logger.info(f"[混合框架] 开始三阶段测试 | 策略={strategy_config.get('strategy_type')}")
        
        results = {}
        
        # 阶段1: 向量化快速回测（初筛）
        backtest_logger.info("[混合框架] 阶段1: 向量化快速回测 (初筛)")
        print("阶段1: 向量化快速回测 (初筛)")
        
        # 获取数据
        df = self._get_test_data(symbol)
        
        # 生成信号并执行向量化回测
        vec_results = self.vector_engine.run_simple_strategy(df)
        
        results['vectorized'] = vec_results
        
        # 初筛判断
        sharpe_threshold = strategy_config.get('sharpe_threshold', 0.5)
        if vec_results['stats']['sharpe'] < sharpe_threshold:
            backtest_logger.warning(f"[混合框架] 策略未通过初筛 | Sharpe={vec_results['stats']['sharpe']:.2f} < {sharpe_threshold}")
            print(f"策略未通过初筛 (Sharpe={vec_results['stats']['sharpe']:.2f} < {sharpe_threshold})，终止测试")
            return None
        
        print(f"✓ 通过初筛 | Sharpe={vec_results['stats']['sharpe']:.2f}")
        
        # 阶段2: 事件驱动精细回测（验证）
        backtest_logger.info("[混合框架] 阶段2: 事件驱动精细回测 (验证)")
        print("\n阶段2: 事件驱动精细回测 (验证)")
        
        # 创建事件驱动策略
        strategy = EventDrivenStrategy(strategy_config)
        
        # 获取ST状态
        is_st = self.data.is_st_stock(symbol) if hasattr(self.data, 'is_st_stock') else False
        
        # 执行事件驱动回测（包含完整的涨跌停限制）
        event_results = self.event_engine.run(
            df, 
            strategy,
            stop_loss_pct=strategy_config.get('stop_loss_pct', 0.05),
            take_profit_pct=strategy_config.get('take_profit_pct', 0.15),
            is_st_stock=is_st,
            stock_symbol=symbol
        )
        
        results['event_driven'] = event_results
        
        print(f"✓ 事件驱动回测完成 | 累计收益={event_results['stats']['total_return']:.2%}")
        
        # 阶段3: 参数敏感性分析
        backtest_logger.info("[混合框架] 阶段3: 参数敏感性分析")
        print("\n阶段3: 参数敏感性分析")
        
        sens_results = self.parameter_sensitivity_analysis(strategy_config, symbol)
        results['sensitivity'] = sens_results
        
        # 生成综合报告
        report = self._generate_report(results, strategy_config)
        
        return {
            'vectorized': vec_results,
            'event_driven': event_results,
            'sensitivity': sens_results,
            'report': report
        }
    
    def batch_backtest(self, strategy_configs, symbol=None):
        """
        批量回测多个策略配置
        
        :param strategy_configs: 策略配置列表
        :param symbol: 股票代码
        :return: 排序后的结果列表
        """
        backtest_logger.info(f"[混合框架] 批量回测 | 策略数量={len(strategy_configs)}")
        
        results = []
        
        for config in strategy_configs:
            try:
                result = self.three_stage_testing(config, symbol)
                if result is not None:
                    results.append(result)
            except Exception as e:
                backtest_logger.error(f"[混合框架] 策略测试失败 | 配置={config} | 错误={str(e)}")
        
        # 按事件驱动阶段的Sharpe比率排序
        results.sort(key=lambda x: x['event_driven']['stats']['sharpe'], reverse=True)
        
        return results
    
    def parameter_sensitivity_analysis(self, strategy_config, symbol=None, perturbation=0.2):
        """
        参数敏感性分析
        
        :param strategy_config: 基准策略配置
        :param symbol: 股票代码
        :param perturbation: 参数扰动幅度（默认20%）
        :return: 敏感性测试结果
        """
        results = []
        strategy_type = strategy_config.get('strategy_type', 'dual_ma')
        
        # 生成扰动参数组合
        param_combinations = self._generate_perturbed_params(strategy_config, perturbation)
        
        # 获取数据
        df = self._get_test_data(symbol)
        is_st = self.data.is_st_stock(symbol) if hasattr(self.data, 'is_st_stock') else False
        
        for params in param_combinations:
            try:
                strategy = EventDrivenStrategy(params)
                result = self.event_engine.run(
                    df, 
                    strategy,
                    stop_loss_pct=strategy_config.get('stop_loss_pct', 0.05),
                    take_profit_pct=strategy_config.get('take_profit_pct', 0.15),
                    is_st_stock=is_st,
                    stock_symbol=symbol
                )
                
                results.append({
                    'params': params,
                    'stats': result['stats'],
                    'deviation_from_base': self._calculate_deviation(result['stats'], strategy_config)
                })
            except Exception as e:
                backtest_logger.error(f"[混合框架] 敏感性测试失败 | 参数={params} | 错误={str(e)}")
        
        # 分析稳定性
        stable_count = sum(1 for r in results if r['deviation_from_base'] < 0.2)
        stability_ratio = stable_count / len(results) if results else 0
        
        return {
            'base_config': strategy_config,
            'perturbation': perturbation,
            'test_results': results,
            'stability_ratio': stability_ratio,
            'is_stable': stability_ratio >= 0.6
        }
    
    def _generate_perturbed_params(self, base_config, perturbation):
        """生成扰动后的参数组合"""
        strategy_type = base_config.get('strategy_type', 'dual_ma')
        params_list = []
        
        if strategy_type == 'dual_ma':
            short = base_config.get('short_window', 5)
            long = base_config.get('long_window', 20)
            
            params_list = [
                {'strategy_type': 'dual_ma', 'short_window': int(short * (1 - perturbation)), 'long_window': long},
                {'strategy_type': 'dual_ma', 'short_window': int(short * (1 + perturbation)), 'long_window': long},
                {'strategy_type': 'dual_ma', 'short_window': short, 'long_window': int(long * (1 - perturbation))},
                {'strategy_type': 'dual_ma', 'short_window': short, 'long_window': int(long * (1 + perturbation))},
                {'strategy_type': 'dual_ma', 'short_window': int(short * (1 - perturbation)), 'long_window': int(long * (1 - perturbation))},
                {'strategy_type': 'dual_ma', 'short_window': int(short * (1 + perturbation)), 'long_window': int(long * (1 + perturbation))}
            ]
        elif strategy_type == 'bollinger':
            window = base_config.get('window', 20)
            std_dev = base_config.get('std_dev', 2.0)
            
            params_list = [
                {'strategy_type': 'bollinger', 'window': int(window * (1 - perturbation)), 'std_dev': std_dev},
                {'strategy_type': 'bollinger', 'window': int(window * (1 + perturbation)), 'std_dev': std_dev},
                {'strategy_type': 'bollinger', 'window': window, 'std_dev': round(std_dev * (1 - perturbation), 2)},
                {'strategy_type': 'bollinger', 'window': window, 'std_dev': round(std_dev * (1 + perturbation), 2)},
                {'strategy_type': 'bollinger', 'window': int(window * (1 - perturbation)), 'std_dev': round(std_dev * (1 - perturbation), 2)},
                {'strategy_type': 'bollinger', 'window': int(window * (1 + perturbation)), 'std_dev': round(std_dev * (1 + perturbation), 2)}
            ]
        
        return params_list
    
    def _calculate_deviation(self, stats, base_config):
        """计算与基准的偏差"""
        # 简化的偏差计算：基于收益和最大回撤的变化
        return 0.5 * abs(stats.get('total_return', 0) - base_config.get('expected_return', 0)) + \
               0.5 * abs(stats.get('max_drawdown', 0) - base_config.get('expected_drawdown', 0))
    
    def _get_test_data(self, symbol):
        """获取测试数据"""
        if symbol and hasattr(self.data, 'fetch_stock_data'):
            df = self.data.fetch_stock_data(symbol)
            if df is None or df.empty:
                raise ValueError(f"无法获取股票数据: {symbol}")
            return df
        else:
            # 生成测试数据
            dates = pd.date_range('2023-01-01', periods=252)
            prices = np.cumprod(1 + np.random.normal(0.001, 0.02, 252)) * 100
            return pd.DataFrame({
                'open': prices,
                'high': prices * 1.02,
                'low': prices * 0.98,
                'close': prices,
                'volume': 1000000 * np.ones(252)
            }, index=dates)
    
    def _generate_report(self, results, strategy_config):
        """生成综合评估报告"""
        vec_stats = results['vectorized']['stats']
        event_stats = results['event_driven']['stats']
        sens_results = results['sensitivity']
        
        # 计算衰减率（事件驱动收益 / 向量化收益）
        decay_ratio = event_stats['total_return'] / vec_stats['total_return'] if vec_stats['total_return'] != 0 else 0
        
        # 评估等级
        if decay_ratio >= 0.8 and sens_results['is_stable']:
            level = '优秀'
            status = '通过所有测试'
        elif decay_ratio >= 0.6 or sens_results['is_stable']:
            level = '良好'
            status = '建议进一步优化'
        else:
            level = '一般'
            status = '需要重大改进'
        
        return {
            'strategy_type': strategy_config.get('strategy_type'),
            'parameters': strategy_config,
            'vectorized_sharpe': vec_stats['sharpe'],
            'event_driven_sharpe': event_stats['sharpe'],
            'decay_ratio': decay_ratio,
            'stability_ratio': sens_results['stability_ratio'],
            'level': level,
            'status': status,
            'recommendations': self._generate_recommendations(results, decay_ratio, sens_results['is_stable'])
        }
    
    def _generate_recommendations(self, results, decay_ratio, is_stable):
        """生成改进建议"""
        recommendations = []
        
        if decay_ratio < 0.6:
            recommendations.append("⚠ 向量化与事件驱动结果差异较大，建议检查策略逻辑")
        
        if not is_stable:
            recommendations.append("⚠ 参数敏感性高，建议优化参数鲁棒性")
        
        if results['event_driven']['stats']['max_drawdown'] > 0.3:
            recommendations.append("⚠ 最大回撤较大，建议增加风险控制")
        
        if results['event_driven']['stats']['sharpe'] < 1.0:
            recommendations.append("⚡ Sharpe比率低于1.0，建议提升策略收益风险比")
        
        if not recommendations:
            recommendations.append("✓ 策略表现稳定，建议进行实盘测试")
        
        return recommendations
    
    def print_report(self, result):
        """打印测试报告"""
        report = result['report']
        
        print("\n" + "="*70)
        print("混合框架三阶段测试报告")
        print("="*70)
        
        print(f"\n【策略信息】")
        print(f"策略类型: {report['strategy_type']}")
        print(f"参数配置: {report['parameters']}")
        print(f"评估等级: {report['level']}")
        print(f"测试状态: {report['status']}")
        
        print(f"\n【阶段1: 向量化初筛】")
        print(f"  Sharpe比率: {result['vectorized']['stats']['sharpe']:.2f}")
        print(f"  累计收益率: {result['vectorized']['stats']['total_return']:.2%}")
        print(f"  最大回撤: {result['vectorized']['stats']['max_drawdown']:.2%}")
        
        print(f"\n【阶段2: 事件驱动验证】")
        print(f"  Sharpe比率: {result['event_driven']['stats']['sharpe']:.2f}")
        print(f"  累计收益率: {result['event_driven']['stats']['total_return']:.2%}")
        print(f"  最大回撤: {result['event_driven']['stats']['max_drawdown']:.2%}")
        print(f"  交易次数: {result['event_driven']['stats']['total_trades']}")
        
        print(f"\n【阶段3: 参数敏感性】")
        print(f"  稳定性比率: {report['stability_ratio']:.2%}")
        print(f"  稳定性判断: {'稳定' if result['sensitivity']['is_stable'] else '不稳定'}")
        print(f"  收益衰减率: {report['decay_ratio']:.2%}")
        
        print(f"\n【改进建议】")
        for rec in report['recommendations']:
            print(f"  {rec}")
        
        print("\n" + "="*70)