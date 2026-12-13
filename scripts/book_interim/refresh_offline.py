"""不联网跑 book refresh:版本号由参数给出,vendor/book/ 里的文件事先备好(见同目录 README.md)。
用法(仓库根目录): python scripts/book_interim/refresh_offline.py <repoe版本> <coe版本> <ee2标签> [日期]"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from poe2radar import book, book_fetch as bf  # noqa: E402

repoe, coe, ee2 = sys.argv[1:4]
today = sys.argv[4] if len(sys.argv) > 4 else None


def get(url):
    if url == bf.REPOE + "version.txt":
        return repoe.encode()
    if url == bf.COE_PAGE:
        return f"poec_data.json?v={coe}".encode()
    if "releases/latest" in url:
        return json.dumps({"tag_name": ee2}).encode()
    raise RuntimeError(url)


sys.exit(book.cmd_refresh(Path("."), get=get, fetch=False, today=today))
