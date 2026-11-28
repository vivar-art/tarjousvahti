import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

HAUT = {
    "💧 Vichy": ["vichy"],
    "🍬 Irtokarkit": ["irtokark", "irtomakei"]
}

SALLITUT_ALUEET = ["paloheinä", "torpparinmäki", "tammisto", "jumbo"]
S_RYHMA_KAUPAT = {
    "Prisma Tammisto": "513971261",
    "Prisma Jumbo": "513971204"
}

def onko_033_koko(tuotenimi):
    nimi = tuotenimi.lower()
    vaarat_koot = ["0,5", "0.5", "1,5", "1.5", "0,75", "0.75", "1,0", "1.0", "1 l", "1l", "2 l", "2l", "50 cl", "500 ml"]
    if any(v in nimi for v in vaarat_koot):
        return False
    oikeat_koot = ["0,33", "0.33", "33 cl", "33cl", "330 ml", "330ml", "24-pack", "24 pack", "24tlk", "24 tlk", "24 plo"]
    return any(o in nimi for o in oikeat_koot)

def onko_hyva_vichy_diili(tuotenimi, hinta_float, onko_kampanja):
    if "vichy" not in tuotenimi.lower():
        return False
    if not onko_033_koko(tuotenimi):
        return False
    nimi_pieni = tuotenimi.lower()
    onko_24pack = any(x in nimi_pieni for x in ["24-pack", "24 pack", "24 x", "24x", "24 plo", "24tlk", "24 tlk"])
    if onko_24pack and hinta_float is not None and hinta_float < 12.0:
        return True
    return onko_kampanja

def poimi_hinta(teksti):
    if not teksti:
        return None
    osuma = re.search(r'(\d+[.,]\d{2})', str(teksti))
    if osuma:
        return float(osuma.group(1).replace(',', '.'))
    return None

# 1. K-RYHMÄ
def hae_k_ryhma(kategoria, hakusanat):
    loydetyt = []
    url = "https://" + "kesko" + ".azure-api.net/v1/search/offers"
    headers = {
        "Ocp-Apim-Subscription-Key": "6b22238282904799817a9c6f75037115",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0"
    }
    for sana in hakusanat:
        payload = {"query": sana, "filters": {"city": ["HELSINKI", "VANTAA"]}, "limit": 100}
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=12)
            print(f"K-ryhmä ({sana}) status: {r.status_code}")
            if r.status_code == 200:
                for tuote in r.json().get("results", []):
                    kaupat = tuote.get("stores", [])
                    osumat = [k for k in kaupat if any(a in k.lower() for a in SALLITUT_ALUEET)]
                    if osumat:
                        nimi = tuote.get("name", "")
                        hinta_num = tuote.get("price", {}).get("amount")
                        if kategoria == "💧 Vichy" and not onko_hyva_vichy_diili(nimi, hinta_num, True):
                            continue
                        loydetyt.append({
                            "kategoria": kategoria,
                            "ketju": "K-Ryhmä",
                            "tuote": nimi,
                            "hinta": f"{hinta_num} €" if hinta_num else "Tarjous",
                            "kauppa": ", ".join(osumat)
                        })
        except Exception as e:
            print("K-ryhmä virhe:", e)
    return loydetyt

# 2. S-RYHMÄ
def hae_s_ryhma(kategoria, hakusanat):
    loydetyt = []
    url = "https://" + "cfapi" + ".voikukka.fi/graphql"
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
        "Origin": "https://s-kaupat.fi",
        "Referer": "https://s-kaupat.fi/"
    }
    query = """query SearchProducts($storeId: ID!, $query: String!) {
      store(id: $storeId) { products(query: $query, limit: 30) { items { name price campaignPrice { price } } } }
    }"""
    for sana in hakusanat:
        for kaupan_nimi, store_id in S_RYHMA_KAUPAT.items():
            try:
                r = requests.post(url, json={"query": query, "variables": {"storeId": store_id, "query": sana}}, headers=headers, timeout=12)
                print(f"S-ryhmä ({kaupan_nimi}, {sana}) status: {r.status_code}")
                if r.status_code == 200:
                    items = r.json().get("data", {}).get("store", {}).get("products", {}).get("items", [])
                    for tuote in items:
                        nimi = tuote.get("name", "")
                        kampanja = tuote.get("campaignPrice")
                        norm_hinta = tuote.get("price")
                        aktiivinen_hinta = kampanja.get("price") if kampanja else norm_hinta
                        onko_ale = bool(kampanja)
                        if kategoria == "💧 Vichy":
                            if onko_hyva_vichy_diili(nimi, aktiivinen_hinta, onko_ale):
                                loydetyt.append({
                                    "kategoria": kategoria,
                                    "ketju": "S-Ryhmä",
                                    "tuote": nimi,
                                    "hinta": f"{aktiivinen_hinta} €",
                                    "kauppa": kaupan_nimi
                                })
                        elif onko_ale and any(s in nimi.lower() for s in hakusanat):
                            loydetyt.append({
                                "kategoria": kategoria,
                                "ketju": "S-Ryhmä",
                                "tuote": nimi,
                                "hinta": f"{aktiivinen_hinta} €",
                                "kauppa": kaupan_nimi
                            })
            except Exception as e:
                print(f"S-ryhmä virhe ({kaupan_nimi}):", e)
    return loydetyt

# 3. TOKMANNI (Oikealla taustaselaimella)
def hae_tokmanni():
    loydetyt = []
    sivut = [
        ("💧 Vichy", "https://tokmanni.fi"),
        ("🍬 Irtokarkit", "https://tokmanni.fi")
    ]
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            for kategoria, url in sivut:
                page.goto(url, wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(2000)
                soup = BeautifulSoup(page.content(), "html.parser")
                
                # Etsitään kaikki tuotekortit renderöidyltä sivulta
                for kortti in soup.select("li.product-item, .product-item-info, [data-testid='product-card'], article"):
                    teksti = " ".join(kortti.stripped_strings)
                    if len(teksti) < 10:
                        continue
                    
                    hinta_num = poimi_hinta(teksti)
                    onko_ale = any(w in teksti.lower() for w in ["tarjous", "norm.", "normaali", "säästä", "ale"])
                    
                    if kategoria == "💧 Vichy" and "vichy" in teksti.lower():
                        # Poimitaan tuotteen nimi (ensimmäinen järkevä rivi, jossa lukee vichy)
                        nimi_rivi = next((r for r in kortti.stripped_strings if "vichy" in r.lower()), "Tokmanni Vichy")
                        if onko_hyva_vichy_diili(nimi_rivi, hinta_num, onko_ale):
                            loydetyt.append({
                                "kategoria": kategoria,
                                "ketju": "Tokmanni",
                                "tuote": nimi_rivi,
                                "hinta": f"{hinta_num:.2f} €".replace('.', ',') if hinta_num else "Tarjous",
                                "kauppa": "Tammisto / Jumbo"
                            })
                    elif kategoria == "🍬 Irtokarkit" and onko_ale:
                        nimi_rivi = next((r for r in kortti.stripped_strings if len(r) > 5), "Tokmanni Irtokarkit")
                        loydetyt.append({
                            "kategoria": kategoria,
                            "ketju": "Tokmanni",
                            "tuote": nimi_rivi,
                            "hinta": f"{hinta_num:.2f} €".replace('.', ',') if hinta_num else "Tarjous",
                            "kauppa": "Tammisto / Jumbo"
                        })
            browser.close()
    except Exception as e:
        print("Tokmanni selainvirhe:", e)
    return loydetyt

# 4. LIDL
def hae_lidl(kategoria, hakusanat):
    loydetyt = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    for sana in hakusanat:
        url = "https://" + "www.lidl.fi" + "/q/search?q=" + sana
        try:
            r = requests.get(url, headers=headers, timeout=12)
            print(f"Lidl ({sana}) status: {r.status_code}")
            soup = BeautifulSoup(r.text, "html.parser")
            for teksti in set(soup.stripped_strings):
                if sana in teksti.lower() and 4 < len(teksti) < 65:
                    if kategoria == "💧 Vichy" and not onko_033_koko(teksti):
                        continue
                    loydetyt.append({
                        "kategoria": kategoria,
                        "ketju": "Lidl",
                        "tuote": teksti,
                        "hinta": "Katso lidl.fi",
                        "kauppa": "Tammisto"
                    })
        except Exception as e:
            print(f"Lidl virhe ({sana}):", e)
    return loydetyt

if __name__ == "__main__":
    kaikki = []
    for kategoria, sanat in HAUT.items():
        kaikki.extend(hae_k_ryhma(kategoria, sanat))
        kaikki.extend(hae_s_ryhma(kategoria, sanat))
        kaikki.extend(hae_lidl(kategoria, sanat))
    kaikki.extend(hae_tokmanni())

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
