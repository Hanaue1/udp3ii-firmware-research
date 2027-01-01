import requests, re, sys
sys.stdout.reconfigure(encoding="utf-8")
h = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36",
     "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"}
for tid in ["7118", "5701", "2310"]:
    u = "https://www.xcore.com/viewtopic.php?t=" + tid
    try:
        r = requests.get(u, headers=h, timeout=30)
        print(u, r.status_code, len(r.text))
        if r.status_code == 200:
            t = re.sub(r"<[^>]+>", " ", r.text)
            t = re.sub(r"\s+", " ", t)
            i = t.find("upgrade")
            print(t[:1500])
    except Exception as e:
        print("ERR", e)