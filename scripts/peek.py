import sys, re
from bs4 import BeautifulSoup
p = sys.argv[1]; mode = sys.argv[2] if len(sys.argv) > 2 else "text"
s = BeautifulSoup(open(p, encoding="utf-8", errors="ignore").read(), "lxml")
art = s.select_one(".entry-content") or s.select_one("article")
if mode == "text":
    t = re.sub(r"\s+", " ", art.get_text(" "))
    i = t.find("Notification No"); print(t[max(0,i-200): max(0,i-200)+int(sys.argv[3]) if len(sys.argv)>3 else 6000])
elif mode == "sched":
    # print text immediately preceding each table
    for i, tb in enumerate(art.find_all("table")):
        prev = tb.find_previous(string=re.compile(r"Schedule|SCHEDULE|per cent", re.I))
        print(i, len(tb.find_all("tr")), "| prev:", re.sub(r"\s+"," ", str(prev))[:160])
