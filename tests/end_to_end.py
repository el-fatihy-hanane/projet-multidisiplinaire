"""Vérifier la chaîne HTTP démarrée en local avec le vrai modèle."""
import argparse
import json
from http.cookiejar import CookieJar
from urllib.request import Request, build_opener, HTTPCookieProcessor, ProxyHandler


def run(base):
    client = build_opener(HTTPCookieProcessor(CookieJar()), ProxyHandler({}))

    def call(path, data=None):
        request = Request(base + path)
        if data is not None:
            request = Request(base + path, data=json.dumps(data).encode(), method="PUT",
                              headers={"Content-Type": "application/json"})
        with client.open(request, timeout=30) as response:
            if path == "/":
                return response.read().decode()
            return json.load(response)

    assert "Vestiaire" in call("/")
    assert call("/api/health")["status"] == "ok"
    metadata = call("/api/meta")
    assert metadata["catalog_total"] > 100000
    base_route = "/api/profiles/nouveau"
    assert call(base_route + "/recommendations")["fallback"]
    colour = "Black" if "Black" in metadata["filters"]["colour"] else metadata["filters"]["colour"][0]
    call(base_route + "/preferences", {"colour": [colour]})
    items = call(base_route + "/recommendations")["items"]
    assert any(reason.get("value") == colour for row in items for reason in row["reasons"])
    item = items[0]["article_id"]
    call(base_route + f"/feedback/{item}", {"value": -1})
    assert item not in {row["article_id"] for row in call(base_route + "/recommendations")["items"]}
    assert call(base_route)["feedback"][item] == -1
    historical = call("/api/profiles/profil-1/recommendations")["items"]
    assert len(historical) == 12 and any(row["reasons"] for row in historical)
    assert call("/api/profiles/profil-1")["feedback"] == {}
    assert call(f"/api/articles/{item}")["article"]["article_id"] == item
    assert call("/api/catalogue?colour=Black&limit=2")["items"]
    assert len(call("/api/report")["test"]) >= 12
    print("OK : interface, parcours nouveau et historique, retours, isolation, filtres, détails et résultats.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:3000")
    run(parser.parse_args().base)
