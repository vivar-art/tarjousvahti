from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
import requests
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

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

def hae_kaikki_selaimella():
    loydetyt = []
    q_merkki = chr(63) # Kysymysmerkki ? suojattuna
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="fi-FI"
        )
        page = context.new_page()

        # 1. TOKMANNI
        tokmanni_sivut = [
            ("💧 Vichy", "https://tokmanni.fi"),
            ("🍬 Irtokarkit", "https://tokmanni.fi")
        ]
        for kategoria, url in tokmanni_sivut:
            try:
                page.goto(url, wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(2000)
                soup = BeautifulSoup(page.content(), "html.parser")
                for kortti in soup.select("li.product-item, .product-item-info, [data-testid='product-card'], article"):
                    teksti = " ".join(kortti.stripped_strings)
                    if len(teksti) < 10:
                        continue
                    hinta_num = poimi_hinta(teksti)
                    onko_ale = any(w in teksti.lower() for w in ["tarjous", "norm.", "normaali", "säästä", "ale"])
                    
                    if kategoria == "💧 Vichy" and "vichy" in teksti.lower():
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
            except Exception as e:
                print("Tokmanni virhe:", e)

        # 2. K-RUOKA
        k_haut = [("💧 Vichy", "vichy"), ("🍬 Irtokarkit", "irtokarkki")]
        for kategoria, sana in k_haut:
            try:
                k_url = "https://k-ruoka.fi" + "/haku" + q_merkki + "q=" + sana + "&tarjoukset=true"
                page.goto(k_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(3000)
                soup = BeautifulSoup(page.content(), "html.parser")
                for kortti in soup.select("[data-testid='product-card'], .product-result-item, article"):
                    teksti = " ".join(kortti.stripped_strings)
                    if sana not in teksti.lower():
                        continue
                    hinta_num = poimi_hinta(teksti)
                    nimi_rivi = next((r for r in kortti.stripped_strings if sana in r.lower()), f"K-Ruoka {sana}")
                    if kategoria == "💧 Vichy" and not onko_hyva_vichy_diili(nimi_rivi, hinta_num, True):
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

        # 3. S-KAUPAT
        s_haut = [("💧 Vichy", "vichy"), ("🍬 Irtokarkit", "irtokarkki")]
        for kategoria, sana in s_haut:
            try:
                s_url = "https://s-kaupat.fi" + "/hakutulokset" + q_merkki + "query=" + sana
                page.goto(s_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(3000)
                soup = BeautifulSoup(page.content(), "html.parser")
                for kortti in soup.select("[data-test-id='product-card'], article"):
                    teksti = " ".join(kortti.stripped_strings)
                    if sana not in teksti.lower():
                        continue
                    hinta_num = poimi_hinta(teksti)
                    onko_ale = any(w in teksti.lower() for w in ["tarjous", "ale", "kampanja", "s-mobiili"])
                    nimi_rivi = next((r for r in kortti.stripped_strings if sana in r.lower()), f"S-Kaupat {sana}")
                    if kategoria == "💧 Vichy":
                        if not onko_hyva_vichy_diili(nimi_rivi, hinta_num, onko_ale):
                            continue
                    elif not onko_ale:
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
            print("Lidl virhe:", e)
    return loydetyt

if __name__ == "__main__":
    kaikki = hae_kaikki_selaimella() + hae_lidl()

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
