import sys
import os

# 测试日志系统
print("=" * 60)
print("日志系统测试")
print("=" * 60)

# 导入日志模块
from src.logger import (
    setup_logger, 
    get_logger, 
    data_logger, 
    backtest_logger,
    log_function_call,
    log_api_call,
    log_error_with_context,
    ContextLogger
)

# 测试1：基本日志功能
print("\n[测试1] 基本日志功能")
logger = get_logger('test')
logger.debug("这是 DEBUG 级别日志")
logger.info("这是 INFO 级别日志")
logger.warning("这是 WARNING 级别日志")
logger.error("这是 ERROR 级别日志")

# 测试2：上下文日志器
print("\n[测试2] 上下文日志器")
context_logger = ContextLogger(logger, {'股票代码': '300750', '策略': '布林带'})
context_logger.info("执行回测")
context_logger.add_context('状态', '成功')
context_logger.info("回测完成")

# 测试3：错误日志
print("\n[测试3] 错误日志")
try:
    result = 1 / 0
except Exception as e:
    log_error_with_context(logger, e, {'操作': '除法', '参数': '1/0'})

# 测试4：函数调用日志装饰器
print("\n[测试4] 函数调用日志装饰器")
@log_function_call(logger)
def test_function(a, b):
    return a + b

result = test_function(1, 2)
print(f"函数返回: {result}")

# 测试5：API调用日志装饰器
print("\n[测试5] API调用日志装饰器")
@log_api_call(logger, '获取股票数据')
def mock_api_call():
    import time
    time.sleep(0.1)
    return {'status': 'success'}

result = mock_api_call()
print(f"API返回: {result}")

# 测试6：预定义模块日志器
print("\n[测试6] 预定义模块日志器")
data_logger.info("数据获取模块日志")
backtest_logger.info("回测模块日志")

# 测试7：检查日志文件
print("\n[测试7] 检查日志文件")
log_dir = 'logs/'
if os.path.exists(log_dir):
    files = os.listdir(log_dir)
    print(f"日志目录: {log_dir}")
    for f in files:
        filepath = os.path.join(log_dir, f)
        size = os.path.getsize(filepath)
        print(f"  {f}: {size} bytes")
else:
    print(f"日志目录不存在: {log_dir}")

print("\n" + "=" * 60)
print("测试完成！")
print("=" * 60)