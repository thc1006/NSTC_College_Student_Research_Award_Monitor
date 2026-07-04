# -*- coding: utf-8 -*-
"""背景輪詢國科會『大專學生研究創作獎』資料更新。
最低資源：單一程序、多數時間在 sleep；每 30 分鐘抓一次。
偵測到更新(資料更新日期改變 或 出現新獲獎年度)即印出完整資訊、寫出 UPDATE_DETECTED.json 並 exit 0。
暫時性連線/TLS 失敗只記錄並續跑，不會結束。"""
import sys, io, ssl, re, time, json, datetime, os
# pythonw / 無 console 環境下 sys.stdout/stderr 會是 None，需防護才不會一啟動就崩潰
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
else:
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
    except Exception:
        pass
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")
import requests, urllib3, certifi
from requests.adapters import HTTPAdapter
from urllib3.util.ssl_ import create_urllib3_context
from bs4 import BeautifulSoup
urllib3.disable_warnings()

URL = "https://wsts.nstc.gov.tw/STSWeb/Award/AwardMultiQuery.aspx"
AWARD_NAME = "大專學生研究創作獎"
BASELINE_DATA_DATE = "資料更新日期：115/06/30"   # 2026-06-30 偵測到的更新，已推進為新基準
BASELINE_MAX_YEAR  = 114
INTERVAL_SEC = 900         # 15 分鐘
MAX_ITERS    = 5000        # 安全上限(~104 天)

HERE = os.path.dirname(os.path.abspath(__file__))
LOG  = os.path.join(HERE, "monitor_poll.log")
HIT  = os.path.join(HERE, "UPDATE_DETECTED.json")


class NstcTlsAdapter(HTTPAdapter):
    def __init__(self, do_verify=True, **kw):
        self._do_verify = do_verify
        super().__init__(**kw)
    def _ctx(self):
        ctx = create_urllib3_context(ciphers="DEFAULT@SECLEVEL=1")
        try:
            ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
        except Exception:
            pass
        if self._do_verify:
            try:
                ctx.load_verify_locations(certifi.where())
            except Exception:
                pass
        else:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        return ctx
    def init_poolmanager(self, *a, **kw):
        kw["ssl_context"] = self._ctx(); return super().init_poolmanager(*a, **kw)
    def proxy_manager_for(self, *a, **kw):
        kw["ssl_context"] = self._ctx(); return super().proxy_manager_for(*a, **kw)


def make_session(do_verify=True):
    s = requests.Session()
    s.mount("https://", NstcTlsAdapter(do_verify=do_verify))
    s.headers.update({
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
        "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
    })
    s._do_verify = do_verify
    return s


def _fields(soup):
    fields = {}
    scope = soup.find("form") or soup
    for el in scope.find_all("input"):
        name = el.get("name")
        if not name:
            continue
        typ = (el.get("type") or "text").lower()
        if typ in ("submit", "button", "image", "reset"):
            continue
        if typ in ("checkbox", "radio"):
            if el.has_attr("checked"):
                fields[name] = el.get("value", "on")
            continue
        fields[name] = el.get("value", "")
    for sel in scope.find_all("select"):
        name = sel.get("name")
        if not name:
            continue
        opt = sel.find("option", selected=True) or sel.find("option")
        fields[name] = (opt.get("value") if opt and opt.has_attr("value")
                        else (opt.get_text(strip=True) if opt else ""))
    for ta in scope.find_all("textarea"):
        if ta.get("name"):
            fields[ta["name"]] = ta.get_text()
    return fields


def _norm(s):
    return "".join((s or "").split())


def _find_target(soup, name):
    want = _norm(name)
    for a in soup.find_all("a", href=True):
        if "__doPostBack" in a["href"] and _norm(a.get_text()) == want:
            m = re.search(r"__doPostBack\('([^']+)','([^']*)'\)", a["href"])
            if m:
                return m.group(1), m.group(2)
    return None, None


def _extract_max_year(soup):
    best = None
    for sel in soup.find_all("select"):
        yrs = [int(o.get_text(strip=True)) for o in sel.find_all("option")
               if o.get_text(strip=True).isdigit() and 80 <= int(o.get_text(strip=True)) <= 130]
        if len(yrs) >= 3:
            best = max(yrs) if best is None else max(best, max(yrs))
    return best


def _fetch_award_page(s):
    v = s._do_verify
    r = s.get(URL, timeout=30, verify=v); r.encoding = "utf-8"
    soup = BeautifulSoup(r.text, "html.parser")
    f = _fields(soup); f["__EVENTTARGET"] = ""; f["__EVENTARGUMENT"] = ""
    f["btnAward.x"] = "10"; f["btnAward.y"] = "10"
    r = s.post(URL, data=f, timeout=30, verify=v, headers={"Referer": URL}); r.encoding = "utf-8"
    soup = BeautifulSoup(r.text, "html.parser")
    tgt, arg = _find_target(soup, AWARD_NAME)
    if not tgt:
        raise RuntimeError("找不到『%s』連結(頁面結構可能已改版)" % AWARD_NAME)
    f = _fields(soup); f["__EVENTTARGET"] = tgt; f["__EVENTARGUMENT"] = arg or ""
    r = s.post(URL, data=f, timeout=30, verify=v, headers={"Referer": URL}); r.encoding = "utf-8"
    return BeautifulSoup(r.text, "html.parser")


def scrape(retries=3):
    last_err = None
    for attempt in range(retries):
        for do_verify in (True, False):
            try:
                s = make_session(do_verify)
                soup = _fetch_award_page(s)
                date_el = soup.find(id="lblDATA_DATE")
                if not date_el:
                    raise RuntimeError("找不到 lblDATA_DATE")
                title_el = soup.find(id="lblTitle")
                page_el = soup.find(id="wUctlAwardQueryPage_grdResult_lblPage")
                total = None
                if page_el:
                    m = re.search(r"共(\d+)筆", page_el.get_text())
                    if m:
                        total = int(m.group(1))
                return {
                    "verified": do_verify,
                    "title": title_el.get_text(strip=True) if title_el else None,
                    "data_date": date_el.get_text(strip=True),
                    "max_year": _extract_max_year(soup),
                    "total": total,
                    "fetched_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
            except Exception as e:
                last_err = e
        if attempt < retries - 1:
            time.sleep(3 * (attempt + 1))
    raise last_err


def log(msg):
    line = "[%s] %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def main():
    log("monitor started | interval=%ds | baseline=%s / year %s"
        % (INTERVAL_SEC, BASELINE_DATA_DATE, BASELINE_MAX_YEAR))
    for i in range(MAX_ITERS):
        try:
            cur = scrape()
            changed = (cur["data_date"] != BASELINE_DATA_DATE) or \
                      (cur["max_year"] is not None and cur["max_year"] > BASELINE_MAX_YEAR)
            if changed:
                log("UPDATE DETECTED -> %s | max_year=%s | total=%s"
                    % (cur["data_date"], cur["max_year"], cur["total"]))
                try:
                    json.dump(cur, open(HIT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                except Exception:
                    pass
                print("\n=== 國科會 大專學生研究創作獎 已更新 ===")
                print(json.dumps(cur, ensure_ascii=False, indent=2))
                return 0
            log("no change (still %s / year %s / %s筆) [check #%d]"
                % (cur["data_date"].split("：")[-1], cur["max_year"], cur["total"], i + 1))
        except Exception as e:
            log("check failed, will retry: %s: %s" % (type(e).__name__, str(e)[:120]))
        time.sleep(INTERVAL_SEC)
    log("reached MAX_ITERS without update; exiting")
    return 2


if __name__ == "__main__":
    sys.exit(main())
