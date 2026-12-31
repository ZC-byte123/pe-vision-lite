"""运行 python -m ledger，在内存中演示一次完整复核。"""
from . import Ledger

db = Ledger(":memory:")
key = db.add("DEMO-01", "坐位体前屈", 1, "14.5")
db.review(key, "已确认")
print(dict(db.rows()[0]))
db.conn.close()
