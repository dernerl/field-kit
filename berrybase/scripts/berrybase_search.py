#!/usr/bin/env python3
"""
Strukturierte Produktsuche auf berrybase.de (Shopware 6 Shop).

Nutzt ausschliesslich oeffentlich erreichbare, server-gerenderte Such-/Produktseiten
(kein Login, kein Store-API-Access-Key noetig). /checkout/, /widgets/ und /account/
sind laut robots.txt disallowed und werden hier bewusst NICHT angefasst -- dieses
Skript kann also Artikel finden und deren Verfuegbarkeit/Preis pruefen, aber keine
Warenkorb-Aktionen ausfuehren. Dafuer siehe SKILL.md (claude-in-chrome Extension).

Reine stdlib -- kein pip install noetig, laeuft ueberall mit python3.

Usage:
    python3 berrybase_search.py search "raspberry pi 5" [--page 2] [--json]
    python3 berrybase_search.py detail "https://www.berrybase.de/raspberry-pi-5-8gb-ram" [--json]
"""
import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

CARD_SPLIT_MARKER = 'class="card product-box'

# Small, non-DOTALL-heavy regexes applied to a single ~2-5KB card chunk each --
# deliberately NOT one giant regex across the whole page (that backtracks badly
# on 70KB+ HTML and can hang for minutes).
RE_SKU = re.compile(r'class="product-ordernumber">\s*([^<\n]+?)\s*</div>')
RE_NAME_URL = re.compile(
    r'<a href="([^"]+)"\s*\n?\s*title="[^"]*"\s*\n?\s*class="product-name[^"]*">\s*([^<]+?)\s*</a>'
)
RE_PRICE = re.compile(r'class="product-price[^"]*">\s*([\d.,]+\s*€)')
RE_AVAILABLE = re.compile(r'class="delivery-information (delivery-available|delivery-soldout)')


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HTTP {e.code} bei {url}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Netzwerkfehler bei {url}: {e.reason}")


def _unescape(s: str) -> str:
    return html.unescape(s).strip()


def parse_search_html(page_html: str):
    chunks = page_html.split(CARD_SPLIT_MARKER)[1:]  # first split part is page head, discard
    seen = set()
    results = []
    for chunk in chunks:
        m_name = RE_NAME_URL.search(chunk)
        if not m_name:
            continue
        url = _unescape(m_name.group(1))
        if url in seen:
            continue  # Shopware renders a hidden duplicate markup block per card in some themes
        seen.add(url)

        m_sku = RE_SKU.search(chunk)
        m_price = RE_PRICE.search(chunk)
        m_avail = RE_AVAILABLE.search(chunk)

        results.append({
            "name": _unescape(m_name.group(2)),
            "url": url,
            "sku": _unescape(m_sku.group(1)) if m_sku else None,
            "price": _unescape(m_price.group(1)) if m_price else None,
            "available": bool(m_avail and m_avail.group(1) == "delivery-available"),
        })

    total_m = re.search(r'([\d.]+)\s*Ergebnisse', page_html)
    return {"total_hits": total_m.group(1) if total_m else None, "results": results}


def search(term: str, page: int = 1):
    q = urllib.parse.urlencode({"search": term, "p": page})
    url = f"https://www.berrybase.de/search?{q}"
    data = parse_search_html(fetch(url))
    data.update({"term": term, "page": page, "search_url": url})
    return data


RE_LDJSON = re.compile(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', re.DOTALL)

# schema.org Offer.availability values that count as "kann bestellt werden".
# LimitedAvailability = wenige auf Lager, PreOrder/BackOrder = bestellbar aber nicht sofort da.
AVAILABLE_SCHEMA_VALUES = {
    "https://schema.org/InStock",
    "https://schema.org/LimitedAvailability",
    "https://schema.org/PreOrder",
    "https://schema.org/BackOrder",
}


def parse_detail_html(page_html: str, url: str):
    """Liest die schema.org Product/Offer JSON-LD-Daten, die Shopware auf jeder
    Produktseite fuer SEO einbettet -- robuster als CSS-Klassen, die sich mit
    Theme-Updates aendern koennen."""
    product = None
    for m in RE_LDJSON.finditer(page_html):
        try:
            data = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        candidates = data if isinstance(data, list) else [data]
        for item in candidates:
            if isinstance(item, dict) and item.get("@type") == "Product":
                product = item
                break
        if product:
            break

    if not product:
        return {"url": url, "name": None, "sku": None, "price": None,
                 "available": False, "error": "kein Product JSON-LD auf der Seite gefunden"}

    offers = product.get("offers")
    offer = (offers[0] if isinstance(offers, list) else offers) or {}
    availability = offer.get("availability", "")
    price = offer.get("price")

    return {
        "url": url,
        "name": product.get("name"),
        "sku": product.get("sku") or product.get("mpn"),
        "price": f"{price:.2f} €".replace(".", ",") if isinstance(price, (int, float)) else price,
        "available": availability in AVAILABLE_SCHEMA_VALUES,
        "availability_raw": availability.rsplit("/", 1)[-1] if availability else None,
    }


def detail(url: str):
    return parse_detail_html(fetch(url), url)


def _print(data, as_json: bool):
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if "results" in data:
        print(f"'{data['term']}' — {len(data['results'])} Treffer auf Seite {data['page']}"
              + (f" (gesamt: {data['total_hits']})" if data["total_hits"] else ""))
        for r in data["results"]:
            mark = "V" if r["available"] else "X"
            print(f"  [{mark}] {r['sku'] or '-':<14} {r['price'] or '-':<12} {r['name']}")
            print(f"        {r['url']}")
    else:
        if data.get("error"):
            print(f"Fehler: {data['error']} ({data['url']})")
            return
        mark = "V" if data["available"] else "X"
        extra = f" [{data['availability_raw']}]" if data.get("availability_raw") else ""
        print(f"[{mark}] {data['sku'] or '-'}  {data['price'] or '-'}  {data['name']}{extra}")
        print(f"    {data['url']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_search = sub.add_parser("search", help="Produktsuche")
    p_search.add_argument("term")
    p_search.add_argument("--page", type=int, default=1)
    p_search.add_argument("--json", action="store_true")

    p_detail = sub.add_parser("detail", help="Einzelnes Produkt per URL pruefen")
    p_detail.add_argument("url")
    p_detail.add_argument("--json", action="store_true")

    args = parser.parse_args()
    if args.cmd == "search":
        _print(search(args.term, args.page), args.json)
    elif args.cmd == "detail":
        _print(detail(args.url), args.json)


if __name__ == "__main__":
    main()
