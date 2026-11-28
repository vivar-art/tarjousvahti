import requests
from bs4 import BeautifulSoup
import json
from datetime import datetime

HAUT = {
    "💧 Vichy": ["vichy"],
    "🍬 Irtokarkit": ["irtokark", "irtomakei"]
}

SALLITUT_ALUEET = ["paloheinä", "torpparinmäki", "tammisto", "jumbo"]
S_RYHMA_KAUPAT = {
    "Prisma Tammisto": "513971261",
    "Prisma Jumbo": "513971204"
}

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
                        loydetyt.append({
                            "kategoria": kategoria,
                            "ketju": "K-Ryhmä",
                            "tuote": tuote.get("name", ""),
                            "hinta": f"{tuote.get('price', {}).get('amount', '?')} €",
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
      store(id: $storeId) { products(query: $query, limit: 30) { items { name campaignPrice { price } } } }
    }"""
    
    for sana in hakusanat:
        for kaupan_nimi, store_id in S_RYHMA_KAUPAT.items():
            try:
                r = requests.post(url, json={"query": query, "variables": {"storeId": store_id, "query": sana}}, headers=headers, timeout=10)
                if r.status_code == 200:
                    items = r.json().get("data", {}).get("store", {}).get("products", {}).get("items", [])
                    for tuote in items:
                        if tuote.get("campaignPrice"):
                            loydetyt.append({
                                "kategoria": kategoria,
                                "ketju": "S-Ryhmä",
                                "tuote": tuote.get("name", ""),
                                "hinta": f"{tuote['campaignPrice'].get('price', '?')} €",
                                "kauppa": kaupan_nimi
                            })
            except Exception:
                pass
    return loydetyt

def hae_tokmanni(kategoria, hakusanat):
    loydetyt = []
    for sana in hakusanat:
        try:
            r = requests.get(f"https://tokmanni.fi{sana}", headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            soup = BeautifulSoup(r.text, "html.parser")
            for tuote in soup.select(".product-item-info"):
                ale = tuote.select_one(".special-price .price")
                if ale:
                    nimi = tuote.select_one(".product-item-link")
                    loydetyt.append({
                        "kategoria": kategoria,
                        "ketju": "Tokmanni",
                        "tuote": nimi.text.strip() if nimi else f"Tokmanni {sana}",
                        "hinta": ale.text.strip(),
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
        "paivitetty": datetime.now().strftime("%d.%m.%Y klo %H:%M"),
        "tarjoukset": uniikit
    }
    with open("tarjoukset.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
