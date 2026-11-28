from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
import requests
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

def onko_033_ja_24pack(koko_teksti):
    nimi = koko_teksti.lower()
    vaarat_koot = ["0,5", "0.5", "1,5", "1.5", "0,75", "0.75", "1,0", "1.0", "1 l", "1l", "2 l", "2l", "50 cl", "500 ml"]
    if any(v in nimi for v in vaarat_koot):
        return False
    onko_33 = "33" in nimi
    onko_24 = "24" in nimi
    return onko_33 and onko_24

def onko_hyva_vichy_diili(koko_teksti, hinta_float, onko_kampanja):
    if "vichy" not in koko_teksti.lower():
        return False
    if not onko_033_ja_24pack(koko_teksti):
        return False
    if hinta_float is not None and hinta_float < 12.0:
        return True
    return onko_kampanja

def onko_irtokarkki(tuotenimi):
    nimi = tuotenimi.lower()
    return any(s in nimi for s in ["irtokark", "irtomakei"])

def poimi_hinta(teksti):
    if not teksti:
        return None
    osumat = re.findall(r'(\d+[.,]\d{2})', str(teksti))
    hinnat = [float(h.replace(',', '.')) for h in osumat if 0.5 < float(h.replace(',', '.')) < 50.0]
    return min(hinnat) if hinnat else None

# 1. TOKMANNI
def hae_tokmanni():
    loydetyt = []
    p = chr(46)
    url = "https://" + "eucs29v2" + p + "ksearchnet" + p + "com/cs/v2/search"
    headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    
    haut = [("💧 Vichy", "vichy"), ("🍬 Irtokarkit", "irtomakeiset")]
    for kategoria, sana in haut:
        payload = {
            "context": {
                "apiKeys": ["klevu-164664249386014933"]
            },
            "recordQueries": [
                {
                    "id": "productList",
                    "typeOfRequest": "SEARCH",
                    "settings": {
                        "query": {"term": sana},
                        "typeOfRecords": ["KLEVU_PRODUCT"],
                        "limit": 40
                    }
                }
            ]
        }
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=12)
            print(f"Tokmanni API ({sana}) status: {r.status_code}")
            if r.status_code == 200:
                tulokset = r.json().get("queryResults", [])
                records = tulokset[0].get("records", []) if tulokset else []
                print(f"  Tokmanni API palautti {len(records)} tuotetta.")
                for prod in records:
                    nimi = prod.get("name", "")
                    koko_teksti = f"{nimi} {prod.get('shortDesc', '')}"
                    sale_price = poimi_hinta(prod.get("salePrice"))
                    orig_price = poimi_hinta(prod.get("price"))
                    hinta_num = sale_price or orig_price
                    onko_ale = (sale_price is not None and orig_price is not None and sale_price < orig_price)
                    
                    if kategoria == "💧 Vichy":
                        if onko_hyva_vichy_diili(koko_teksti, hinta_num, onko_ale):
                            loydetyt.append({
                                "kategoria": kategoria,
                                "ketju": "Tokmanni",
                                "tuote": nimi,
                                "hinta": f"{hinta_num:.2f} €".replace('.', ',') if hinta_num else "Tarjous",
                                "kauppa": "Tammisto / Jumbo"
                            })
                    elif kategoria == "🍬 Irtokarkit" and onko_ale and onko_irtokarkki(koko_teksti):
                        loydetyt.append({
                            "kategoria": kategoria,
                            "ketju": "Tokmanni",
                            "tuote": nimi,
                            "hinta": f"{hinta_num:.2f} €".replace('.', ',') if hinta_num else "Tarjous",
                            "kauppa": "Tammisto / Jumbo"
                        })
        except Exception as e:
            print("Tokmanni API virhe:", e)
    return loydetyt

# 2. K-RUOKA & 3. S-KAUPAT
def hae_selaimella():
    loydetyt = []
    q_merkki = chr(63)
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="fi-FI"
        )
        page = context.new_page()

        # K-RUOKA
        k_haut = [("💧 Vichy", "vichy"), ("🍬 Irtokarkit", "irtokarkki")]
        for kategoria, sana in k_haut:
            try:
                k_url = "https://k-ruoka.fi" + "/haku" + q_merkki + "q=" + sana + "&tarjoukset=true"
                page.goto(k_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(2000)
                try:
                    page.locator("button:has-text('Hyväksy')").first.click(timeout=3000)
                    page.wait_for_timeout(2000)
                except Exception:
                    pass
                soup = BeautifulSoup(page.content(), "html.parser")
                kortit = soup.select("[data-testid='product-card'], .product-result-item, article")
                print(f"K-Ruoka ({sana}) löysi {len(kortit)} korttia.")
                for kortti in kortit:
                    teksti = " ".join(kortti.stripped_strings)
                    hinta_num = poimi_hinta(teksti)
                    if kategoria == "💧 Vichy":
                        if not onko_hyva_vichy_diili(teksti, hinta_num, True):
                            continue
                        nimi_rivi = next((r for r in kortti.stripped_strings if "vichy" in r.lower()), "K-Ruoka Vichy 0,33 l 24-pack")
                    else:
                        nimi_rivi = next((r for r in kortti.stripped_strings if onko_irtokarkki(r)), "")
                        if not nimi_rivi:
                            continue
                    loydetyt.append({
                        "kategoria": kategoria,
                        "ketju": "K-Ryhmä",
                        "tuote": nimi_rivi,
                        "hinta": f"{hinta_num:.2f} €".replace('.', ',') if hinta_num else "Tarjous",
                        "kauppa": "Paloheinä / Torpparinmäki / Tammisto / Jumbo"
                    })
            except Exception as e:
                print("K-Ruoka virhe:", e)

        # S-KAUPAT
        s_haut = [("💧 Vichy", "vichy"), ("🍬 Irtokarkit", "irtokarkki")]
        for kategoria, sana in s_haut:
            try:
                s_url = "https://s-kaupat.fi" + "/hakutulokset" + q_merkki + "query=" + sana
                page.goto(s_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(3000)
                soup = BeautifulSoup(page.content(), "html.parser")
                kortit = soup.select("[data-test-id='product-card'], article")
                print(f"S-Kaupat ({sana}) löysi {len(kortit)} korttia.")
                for kortti in kortit:
                    teksti = " ".join(kortti.stripped_strings)
                    hinta_num = poimi_hinta(teksti)
                    onko_ale = any(w in teksti.lower() for w in ["tarjous", "ale", "kampanja", "s-mobiili"])
                    if kategoria == "💧 Vichy":
                        if not onko_hyva_vichy_diili(teksti, hinta_num, onko_ale):
                            continue
                        nimi_rivi = next((r for r in kortti.stripped_strings if "vichy" in r.lower()), "S-Kaupat Vichy 0,33 l 24-pack")
                    else:
                        if not onko_ale:
                            continue
                        nimi_rivi = next((r for r in kortti.stripped_strings if onko_irtokarkki(r)), "")
                        if not nimi_rivi:
                            continue
                    loydetyt.append({
                        "kategoria": kategoria,
                        "ketju": "S-Ryhmä",
                        "tuote": nimi_rivi,
                        "hinta": f"{hinta_num:.2f} €".replace('.', ',') if hinta_num else "Tarjous",
                        "kauppa": "Prisma Tammisto / Jumbo"
                    })
            except Exception as e:
                print("S-Kaupat virhe:", e)

        browser.close()
    return loydetyt

# 4. LIDL
def hae_lidl():
    loydetyt = []
    q_merkki = chr(63)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    haut = [("💧 Vichy", "vichy"), ("🍬 Irtokarkit", "irtokarkki")]
    for kategoria, sana in haut:
        try:
            l_url = "https://lidl.fi" + "/q/search" + q_merkki + "q=" + sana
            r = requests.get(l_url, headers=headers, timeout=12)
            soup = BeautifulSoup(r.text, "html.parser")
            for teksti in set(soup.stripped_strings):
                if 4 < len(teksti) < 65:
                    if kategoria == "💧 Vichy":
                        if "vichy" not in teksti.lower() or not onko_033_ja_24pack(teksti):
                            continue
                    else:
                        if not onko_irtokarkki(teksti):
                            continue
                    loydetyt.append({
                        "kategoria": kategoria,
                        "ketju": "Lidl",
                        "tuote": teksti,
                        "hinta": "Katso lidl.fi",
                        "kauppa": "Tammisto"
                    })
        except Exception as e:
            print("Lidl virhe:", e)
    return loydetyt

if __name__ == "__main__":
    kaikki = hae_tokmanni() + hae_selaimella() + hae_lidl()

    uniikit = []
    nahdyt = set()
    for item in kaikki:
        avain = (item["ketju"], item["tuote"], item["kauppa"])
        if avain not in nahdyt:
            nahdyt.add(avain)
            uniikit.append(item)

    print(f"Löydettiin yhteensä {len(uniikit)} tarjousta.")
    data = {
        "paivitetty": datetime.now(ZoneInfo("Europe/Helsinki")).strftime("%d.%m.%Y klo %H:%M"),
        "tarjoukset": uniikit
    }
    with open("tarjoukset.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
