import os, sys

# 保证从任意工作目录运行 pytest 时都能导入 backend 包
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
