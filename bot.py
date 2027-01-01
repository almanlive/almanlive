import os
from datetime import datetime, timezone

import pandas as pd
import requests
import yfinance as yf

# Takip listesi: istediğin gibi ekle/çıkar. BIST hisseleri .IS, coinler -USD ile biter.
SEMBOLLER = [
    "THYAO.IS", "ASELS.IS", "GARAN.IS", "AKBNK.IS", "EREGL.IS", "TUPRS.IS",
    "KCHOL.IS", "SISE.IS", "BIMAS.IS", "FROTO.IS", "SAHOL.IS", "TCELL.IS",
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA",
    "BTC-USD", "ETH-USD", "SOL-USD", "BNB-USD", "XRP-USD", "AVAX-USD",
]


def analiz(df):
    """Günlük veriden kırılım veya kırılıma yakın durumu bulur."""
    if len(df) < 60:
        return None
    son = df.iloc[-1]
    onceki = df.iloc[:-1]
    direnc = onceki["High"].tail(20).max()
    hacim_ort = onceki["Volume"].tail(20).mean()
    ema50 = df["Close"].ewm(span=50, adjust=False).mean().iloc[-1]
    onceki_kapanis = df["Close"].shift()
    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - onceki_kapanis).abs(),
        (df["Low"] - onceki_kapanis).abs(),
    ], axis=1).max(axis=1)
    atr = tr.tail(14).mean()
    kapanis = son["Close"]
    hacim_kat = son["Volume"] / hacim_ort if hacim_ort > 0 else 0

    if kapanis <= ema50:
        return None
    if kapanis > direnc and hacim_kat >= 1.5:
        tur, giris = "KIRDI", kapanis
    elif direnc * 0.97 <= kapanis <= direnc:
        tur, giris = "YAKIN", direnc
    else:
        return None

    risk = 1.5 * atr
    return {
        "tur": tur, "kapanis": kapanis, "direnc": direnc, "hacim": hacim_kat,
        "giris": giris, "stop": giris - risk,
        "tp1": giris + risk, "tp2": giris + 2 * risk,
        "uzaklik": (direnc - kapanis) / direnc * 100,
    }


def veri_al(sembol):
    df = yf.download(sembol, period="1y", interval="1d",
                     progress=False, auto_adjust=True, multi_level_index=False)
    df = df.dropna()
    if df.empty:
        return None
    bugun = datetime.now(timezone.utc).date()
    # BIST dışında bugünkü mum henüz kapanmadı, at
    if not sembol.endswith(".IS") and df.index[-1].date() >= bugun:
        df = df.iloc[:-1]
    # Eski veriyi (tatil, hafta sonu) tekrar gönderme
    if df.empty or (bugun - df.index[-1].date()).days > 1:
        return None
    return df


def yaz(sembol, s):
    baslik = "✅ KIRDI" if s["tur"] == "KIRDI" else f"👀 YAKIN (%{s['uzaklik']:.1f} kaldı)"
    return (f"{sembol}  {baslik}\n"
            f"Kapanış: {s['kapanis']:.6g} | Direnç: {s['direnc']:.6g}\n"
            f"Giriş: {s['giris']:.6g}\n"
            f"Stop: {s['stop']:.6g}\n"
            f"TP1: {s['tp1']:.6g} | TP2: {s['tp2']:.6g}\n"
            f"Hacim: ortalamanın {s['hacim']:.1f} katı")


def gonder(metin):
    r = requests.post(
        f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage",
        data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": metin},
        timeout=30,
    )
    if not r.ok:
        raise SystemExit(f"Telegram hatası: {r.status_code} {r.text}")


def main():
    bulunan, hatali = [], []
    for sembol in SEMBOLLER:
        try:
            df = veri_al(sembol)
            s = analiz(df) if df is not None else None
            if s:
                bulunan.append((sembol, s))
        except Exception as e:
            print(sembol, e)
            hatali.append(sembol)

    bulunan.sort(key=lambda x: (x[1]["tur"] != "KIRDI", x[1]["uzaklik"]))
    parcalar = [yaz(a, b) for a, b in bulunan[:10]] or ["Bugün uygun aday yok."]
    if hatali:
        parcalar.append("Veri alınamayan: " + ", ".join(hatali))
    parcalar.append("Not: Otomatik tarama, yatırım tavsiyesi değil. "
                    "YAKIN olanlarda direncin üstünde kapanış bekle.")
    gonder("\n\n".join(parcalar))


if __name__ == "__main__":
    main()
