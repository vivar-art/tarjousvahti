import requests
from bs4 import BeautifulSoup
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

def hae_k_ryhma(kategoria, hakusanat):
    loydetyt = []
    url = "https://azure-api.net"
    headers = {"Ocp-Apim-Subscription-Key": "6b22238282904799817a9c6f75037115", "Content-Type": "application/json"}
    for sana in hakusanat:
        payload = {"query": sana, "filters": {"city": ["HELSINKI", "VANTAA"]}, "limit": 100}
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=10)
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
                            "hinta": f"{hinta_num} €" if hinta_num else "Katso tarjous",
                            "kauppa": ", ".join(osumat)
                        })
        except Exception:
            pass
    return loydetyt

def hae_s_ryhma(kategoria, hakusanat):
    loydetyt = []
    url = "https://voikukka.fi"
    headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    query = """query SearchProducts($storeId: ID!, $query: String!) {
      store(id: $storeId) { products(query: $query, limit: 30) { items { name price campaignPrice { price } } } }
    }"""
    for sana in hakusanat:
        for kaupan_nimi, store_id in S_RYHMA_KAUPAT.items():
            try:
                r = requests.post(url, json={"query": query, "variables": {"storeId": store_id, "query": sana}}, headers=headers, timeout=10)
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
                        elif onko_ale:
                            loydetyt.append({
                                "kategoria": kategoria,
                                "ketju": "S-Ryhmä",
                                "tuote": nimi,
                                "hinta": f"{aktiivinen_hinta} €",
                                "kauppa": kaupan_nimi
                            })
            except Exception:
                pass
    return loydetyt

def hae_tokmanni(kategoria, hakusanat):
    loydetyt = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "fi-FI,fi;q=0.9"
    }
    sivut = []
    if kategoria == "💧 Vichy":
        sivut.append("https://tokmanni.fi")
    else:
        for sana in hakusanat:
            sivut.append(f"https://tokmanni.fi{sana}")

    for url in sivut:
        try:
            r = requests.get(url, headers=headers, timeout=12)
            soup = BeautifulSoup(r.text, "html.parser")
            for script in soup.find_all("script", type="application/ld+json"):
                try:
                    data = json.loads(script.string)
                    if isinstance(data, dict) and data.get("@type") == "ItemList":
                        for item in data.get("itemListElement", []):
                            prod = item.get("item", {})
                            nimi = prod.get("name", "")
                            offers = prod.get("offers", {})
                            hinta_num = poimi_hinta(offers.get("price"))
                            if kategoria == "💧 Vichy" and "vichy" in nimi.lower():
                                if onko_hyva_vichy_diili(nimi, hinta_num, False):
                                    loydetyt.append({
                                        "kategoria": kategoria,
                                        "ketju": "Tokmanni",
                                        "tuote": nimi,
                                        "hinta": f"{hinta_num:.2f} €".replace('.', ','),
                                        "kauppa": "Tammisto / Jumbo"
                                    })
                except Exception:
                    pass

            for kortti in soup.select(".product-item-info, [data-container='product-grid']"):
                teksti = " ".join(kortti.stripped_strings)
                nimi_el = kortti.select_one(".product-item-link, a")
                nimi = nimi_el.text.strip() if nimi_el else ""
                if not nimi:
                    continue
                onko_ale = "tarjoushinta" in teksti.lower() or "normaalihinta" in teksti.lower() or "-" in teksti
                hinta_num = poimi_hinta(teksti)
                if kategoria == "💧 Vichy" and "vichy" in nimi.lower():
                    if onko_hyva_vichy_diili(nimi, hinta_num, onko_ale):
                        loydetyt.append({
                            "kategoria": kategoria,
                            "ketju": "Tokmanni",
                            "tuote": nimi,
                            "hinta": f"{hinta_num:.2f} €".replace('.', ',') if hinta_num else "Tarjous",
                            "kauppa": "Tammisto / Jumbo"
                        })
                elif kategoria == "🍬 Irtokarkit" and any(s in nimi.lower() for s in hakusanat) and onko_ale:
                    loydetyt.append({
                        "kategoria": kategoria,
                        "ketju": "Tokmanni",
                        "tuote": nimi,
                        "hinta": f"{hinta_num:.2f} €".replace('.', ',') if hinta_num else "Tarjous",
                        "kauppa": "Tammisto / Jumbo"
                    })
        except Exception:
            pass
    return loydetyt

def hae_lidl(kategoria, hakusanat):
    loydetyt = []
    for sana in hakusanat:
        try:
            r = requests.get(f"https://lidl.fi{sana}", headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            soup = BeautifulSoup(r.text, "html.parser")
            for teksti in set(soup.stripped_strings):
                if sana in teksti.lower() and len(teksti) < 60:
                    if kategoria == "💧 Vichy" and not onko_033_koko(teksti):
                        continue
                    loydetyt.append({
                        "kategoria": kategoria,
                        "ketju": "Lidl",
                        "tuote": teksti,
                        "hinta": "Katso lidl.fi",
                        "kauppa": "Tammisto"
                    })
        except Exception:
            pass
    return loydetyt

if __name__ == "__main__":
    kaikki = []
    for kategoria, sanat in HAUT.items():
        kaikki.extend(hae_k_ryhma(kategoria, sanat))
        kaikki.extend(hae_s_ryhma(kategoria, sanat))
        kaikki.extend(hae_tokmanni(kategoria, sanat))
        kaikki.extend(hae_lidl(kategoria, sanat))

    uniikit = []
    nahdyt = set()
    for item in kaikki:
        avain = (item["ketju"], item["tuote"], item["kauppa"])
        if avain not in nahdyt:
            nahdyt.add(avain)
            uniikit.append(item)

    data = {
        "paivitetty": datetime.now(ZoneInfo("Europe/Helsinki")).strftime("%d.%m.%Y klo %H:%M"),
        "tarjoukset": uniikit
    }
        with open("tarjoukset.json", "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
