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
            else:
                print("  Tokmanni vastaus:", r.text[:200])
        except Exception as e:
            print("Tokmanni API virhe:", e)
    return loydetyt
