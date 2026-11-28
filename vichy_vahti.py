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
    return ("33" in nimi) and ("24" in nimi)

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

def hyvaksy_evasteet(page):
    for teksti in ["Hyväksy kaikki", "Hyväksy", "Salli kaikki", "Accept all"]:
        try:
            nappi = page.locator(f"button:has-text('{teksti}')").first
            if nappi.is_visible(timeout=1500):
                nappi.click()
                page.wait_for_timeout(1500)
                return
        except Exception:
            pass

def hae_kaikki_selaimella():
    loydetyt = []
    q = chr(63)
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="fi-FI"
        )
        page = context.new_page()

        # 1. TOKMANNI
        t_haut = [("💧 Vichy", "vichy"), ("🍬 Irtokarkit", "irtomakeiset")]
        for kategoria, sana in t_haut:
            try:
                t_url = "https://tokmanni.fi" + q + "q=" + sana
                page.goto(t_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(2000)
                hyvaksy_evasteet(page)
                page.wait_for_timeout(2000)
                
                soup = BeautifulSoup(page.content(), "html.parser")
                kortit = soup.select("li.product-item, .product-item-info, [data-testid='product-card'], article")
                print(f"Tokmanni ({sana}) löysi {len(kortit)} korttia.")
                
                for kortti in kortit:
                    teksti = " ".join(kortti.stripped_strings)
                    hinta_num = poimi_hinta(teksti)
                    onko_ale = any(w in teksti.lower() for w in ["tarjous", "norm.", "normaali", "säästä", "ale", "kampanja"])
                    
                    if kategoria == "💧 Vichy":
                        if onko_hyva_vichy_diili(teksti, hinta_num, onko_ale):
                            nimi_rivi = next((r for r in kortti.stripped_strings if "vichy" in r.lower()), "Tokmanni Vichy 0,33 l 24-pack")
                            loydetyt.append({
                                "kategoria": kategoria,
                                "ketju": "Tokmanni",
                                "tuote": nimi_rivi,
                                "hinta": f"{hinta_num:.2f} €".replace('.', ',') if hinta_num else "Tarjous",
                                "kauppa": "Tammisto / Jumbo"
                            })
                    elif kategoria == "🍬 Irtokarkit" and onko_ale and onko_irtokarkki(teksti):
                        nimi_rivi = next((r for r in kortti.stripped_strings if onko_irtokarkki(r)), "Tokmanni Irtokarkit")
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
                k_url = "https://k-ruoka.fi" + q + "q=" + sana + "&tarjoukset=true"
                page.goto(k_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(2000)
                hyvaksy_evasteet(page)
                page.wait_for_timeout(2000)
                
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

        # 3. S-KAUPAT
        s_haut = [("💧 Vichy", "vichy"), ("🍬 Irtokarkit", "irtokarkki")]
        for kategoria, sana in s_haut:
            try:
                s_url = "https://s-kaupat.fi" + q + "query=" + sana
                page.goto(s_url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(2500)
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
    q = chr(63)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    haut = [("💧 Vichy", "vichy"), ("🍬 Irtokarkit", "irtokarkki")]
    for kategoria, sana in haut:
        try:
            l_url = "https://lidl.fi" + q + "q=" + sana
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
