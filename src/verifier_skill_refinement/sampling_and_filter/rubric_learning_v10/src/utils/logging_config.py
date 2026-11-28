"""全局日志配置：被任一模块 import 一次即生效，各业务文件直接用 logging.info/debug。

级别由环境变量 LOG_LEVEL 控制，默认 INFO；调试时 LOG_LEVEL=DEBUG，
DEBUG 下各步骤会输出完整提示词、模型原始返回和校对过程。

    LOG_LEVEL=DEBUG python src/orchestrator/run_one_sample.py ...

每行日志都带 [文件名:行号]，直接按它去代码里定位这条日志是谁打的。
"""
import logging
import os

LOG_LEVEL = (os.environ.get("LOG_LEVEL") or "INFO").strip().upper()
LOG_FORMAT = "%(asctime)s %(levelname)s [%(filename)s:%(lineno)d] %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT, datefmt=DATE_FORMAT)

# DEBUG 下这几个库会打印连接细节和图片字节，淹没流程日志，统一压到 WARNING。
for _name in ("urllib3", "requests", "PIL", "httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)
