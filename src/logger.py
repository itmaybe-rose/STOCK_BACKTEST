# 日志系统模块
import logging
import os
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from functools import wraps
import traceback

class LoggerConfig:
    """日志配置类"""
    
    # 日志级别
    LEVEL = logging.INFO
    
    # 日志格式
    FORMAT = '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s'
    DATE_FORMAT = '%Y-%m-%d %H:%M:%S'
    
    # 日志文件配置
    LOG_DIR = 'logs/'
    LOG_FILE = 'stock_backtest.log'
    MAX_BYTES = 10 * 1024 * 1024  # 10MB
    BACKUP_COUNT = 5
    
    # 控制台输出配置
    CONSOLE_OUTPUT = True
    CONSOLE_LEVEL = logging.INFO
    
    # 文件输出配置
    FILE_OUTPUT = True
    FILE_LEVEL = logging.DEBUG
    
    # 异常日志文件
    ERROR_LOG_FILE = 'errors.log'


def setup_logger(name=None, config=None):
    """
    设置并返回日志器
    
    :param name: 日志器名称（默认为根日志器）
    :param config: 日志配置对象
    :return: Logger 实例
    """
    if config is None:
        config = LoggerConfig
    
    # 创建日志目录
    if config.FILE_OUTPUT:
        os.makedirs(config.LOG_DIR, exist_ok=True)
    
    # 获取或创建日志器
    logger = logging.getLogger(name)
    
    # 防止重复配置
    if logger.handlers:
        return logger
    
    # 防止日志传递到根日志器，避免重复输出
    logger.propagate = False
    
    # 设置日志级别
    logger.setLevel(logging.DEBUG)
    
    # 创建格式器
    formatter = logging.Formatter(config.FORMAT, config.DATE_FORMAT)
    
    # 控制台处理器
    if config.CONSOLE_OUTPUT:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(config.CONSOLE_LEVEL)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
    
    # 文件处理器（按大小轮转）
    if config.FILE_OUTPUT:
        log_path = os.path.join(config.LOG_DIR, config.LOG_FILE)
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=config.MAX_BYTES,
            backupCount=config.BACKUP_COUNT,
            encoding='utf-8'
        )
        file_handler.setLevel(config.FILE_LEVEL)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    
    # 错误日志处理器（单独记录错误）
    if config.FILE_OUTPUT:
        error_log_path = os.path.join(config.LOG_DIR, config.ERROR_LOG_FILE)
        error_handler = RotatingFileHandler(
            error_log_path,
            maxBytes=config.MAX_BYTES,
            backupCount=config.BACKUP_COUNT,
            encoding='utf-8'
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(formatter)
        logger.addHandler(error_handler)
    
    return logger


# 创建模块级日志器
def get_logger(module_name):
    """
    获取指定模块的日志器
    
    :param module_name: 模块名称
    :return: Logger 实例
    """
    return setup_logger(module_name)


# 全局日志器
root_logger = setup_logger()


class ContextLogger:
    """上下文日志器，用于记录操作上下文"""
    
    def __init__(self, logger, context=None):
        self.logger = logger
        self.context = context or {}
    
    def add_context(self, key, value):
        """添加上下文信息"""
        self.context[key] = value
    
    def _format_message(self, msg):
        """格式化消息，添加上下文"""
        if self.context:
            context_str = ' | ' + ' | '.join(f"{k}={v}" for k, v in self.context.items())
            return f"{msg}{context_str}"
        return msg
    
    def info(self, msg, *args, **kwargs):
        self.logger.info(self._format_message(msg), *args, **kwargs)
    
    def debug(self, msg, *args, **kwargs):
        self.logger.debug(self._format_message(msg), *args, **kwargs)
    
    def warning(self, msg, *args, **kwargs):
        self.logger.warning(self._format_message(msg), *args, **kwargs)
    
    def error(self, msg, *args, **kwargs):
        self.logger.error(self._format_message(msg), *args, **kwargs)
    
    def critical(self, msg, *args, **kwargs):
        self.logger.critical(self._format_message(msg), *args, **kwargs)
    
    def exception(self, msg, *args, **kwargs):
        self.logger.exception(self._format_message(msg), *args, **kwargs)


def log_function_call(logger, level=logging.INFO):
    """
    函数调用日志装饰器
    
    :param logger: 日志器实例
    :param level: 日志级别
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            func_name = func.__name__
            logger.log(level, f"[调用] {func_name} | args={args[:3]}... | kwargs={kwargs}")
            try:
                result = func(*args, **kwargs)
                logger.log(level, f"[完成] {func_name} | 返回类型={type(result).__name__}")
                return result
            except Exception as e:
                logger.error(f"[异常] {func_name} | 错误={str(e)}")
                logger.exception(f"函数 {func_name} 执行异常")
                raise
        return wrapper
    return decorator


def log_api_call(logger, api_name):
    """
    API调用日志装饰器
    
    :param logger: 日志器实例
    :param api_name: API名称
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            logger.info(f"[API] {api_name} | 开始调用")
            start_time = datetime.now()
            try:
                result = func(*args, **kwargs)
                elapsed = (datetime.now() - start_time).total_seconds()
                logger.info(f"[API] {api_name} | 成功 | 耗时={elapsed:.2f}s")
                return result
            except Exception as e:
                elapsed = (datetime.now() - start_time).total_seconds()
                logger.error(f"[API] {api_name} | 失败 | 耗时={elapsed:.2f}s | 错误={str(e)}")
                logger.exception(f"API {api_name} 调用异常")
                raise
        return wrapper
    return decorator


def log_backtest_trade(logger, trade_info):
    """
    记录回测交易
    
    :param logger: 日志器实例
    :param trade_info: 交易信息字典
    """
    trade_type = trade_info.get('type', 'unknown')
    date = trade_info.get('date', 'unknown')
    price = trade_info.get('price', 0)
    shares = trade_info.get('shares', 0)
    cash = trade_info.get('cash', 0)
    reason = trade_info.get('reason', '')
    
    logger.info(f"[交易] {trade_type} | 日期={date} | 价格={price:.2f} | 数量={shares} | 现金={cash:.2f} | 原因={reason}")


def log_error_with_context(logger, error, context=None):
    """
    记录错误及其上下文
    
    :param logger: 日志器实例
    :param error: 错误对象
    :param context: 上下文信息字典
    """
    context = context or {}
    context_str = ' | ' + ' | '.join(f"{k}={v}" for k, v in context.items()) if context else ''
    
    logger.error(f"[错误] {str(error)}{context_str}")
    logger.exception("详细错误信息")


def log_performance_metrics(logger, metrics):
    """
    记录回测性能指标
    
    :param logger: 日志器实例
    :param metrics: 性能指标字典
    """
    logger.info("=" * 50)
    logger.info("[回测结果]")
    for key, value in metrics.items():
        if isinstance(value, float):
            if '率' in key or '回撤' in key:
                logger.info(f"  {key}: {value:.2%}") 
            else:
                logger.info(f"  {key}: {value:.2f}")
        else:
            logger.info(f"  {key}: {value}")
    logger.info("=" * 50)


# 预定义的模块日志器
data_logger = get_logger('data_fetcher')
backtest_logger = get_logger('backtester')
strategy_logger = get_logger('strategy')
web_logger = get_logger('web')