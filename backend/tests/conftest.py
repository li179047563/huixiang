import os, tempfile
# 全量测试统一用一个全新 sqlite，避免各测试文件各自 setdefault 互相污染
_fd, _path = tempfile.mkstemp(prefix="huixiang_test_", suffix=".db")
os.close(_fd)
os.environ["DATABASE_URL"] = f"sqlite:///{_path}"
