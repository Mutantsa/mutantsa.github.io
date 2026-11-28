"""업비트 KRW 마켓 1시간봉 스냅샷 (박스권 스캐너용).

업비트 API는 브라우저 요청(Origin 헤더 있음)을 10초에 1회로 제한해서, 스캐너가 직접 부를 수 없다.
GitHub Actions(.github/workflows/upbit-snapshot.yml)가 매시간 이 스크립트를 돌려 결과를
upbit-data 브랜치에 덮어쓰고, box-scan 페이지가 raw.githubusercontent.com 에서 읽는다.

출력 JSON:
  ts      스냅샷 시각 (ms)
  usdkrw  KRW-USDT 현재가 (거래대금 $ 환산용)
  m       [{id: 'KRW-BTC', ko: '비트코인', w: 유의 종목 여부, v: 24h 거래대금(원), t0: 첫 봉 시작(ms), c: [[고가, 저가, 종가], ...]}]
          봉은 오래된 것부터, 1시간 간격, 최대 200개 (마지막 봉은 진행 중)

    python3 upbit_snapshot.py out.json
"""
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

U = 'https://api.upbit.com/v1/'


def get(path):
    for k in range(6):
        try:
            req = urllib.request.Request(U + path, headers={'Accept': 'application/json', 'User-Agent': 'box-scan-snapshot'})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503):
                time.sleep(1 + k)
                continue
            raise
        except urllib.error.URLError:
            time.sleep(2 + k)
    raise RuntimeError('failed: ' + path)


def sig(x):
    v = float(f'{x:.6g}')
    return int(v) if v.is_integer() else v


def main(out):
    mk = [m for m in get('market/all?isDetails=true') if m['market'].startswith('KRW-')]
    tk = {t['market']: t for t in get('ticker/all?quote_currencies=KRW')}
    usdkrw = float(tk.get('KRW-USDT', {}).get('trade_price') or 1400)
    rows = []
    for m in mk:
        mid = m['market']
        time.sleep(0.14)
        try:
            cs = get(f'candles/minutes/60?market={mid}&count=200')
        except Exception as e:
            print('skip', mid, e, file=sys.stderr)
            continue
        if not cs:
            continue
        cs = cs[::-1]
        t0 = int(datetime.strptime(cs[0]['candle_date_time_utc'], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc).timestamp() * 1000)
        ev = m.get('market_event') or {}
        rows.append({'id': mid, 'ko': m.get('korean_name', ''), 'w': bool(ev.get('warning')),
                     'v': round(float(tk.get(mid, {}).get('acc_trade_price_24h') or 0)), 't0': t0,
                     'c': [[sig(c['high_price']), sig(c['low_price']), sig(c['trade_price'])] for c in cs]})
    data = {'ts': int(time.time() * 1000), 'usdkrw': usdkrw, 'm': rows}
    with open(out, 'w') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print(f'{len(rows)} markets -> {out}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'upbit.json')
