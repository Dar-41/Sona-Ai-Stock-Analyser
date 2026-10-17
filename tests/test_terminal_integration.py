"""Test integration of terminal into Sona AI application."""
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_routes():
    print("Testing GET / ...")
    r = client.get("/")
    assert r.status_code == 200, f"Root failed: {r.status_code}"
    assert 'id="terminal"' in r.text, "Terminal section missing from landing.html"
    assert 'Terminal' in r.text, "Terminal link missing from landing.html"
    print("✅ Landing page with #terminal section loads successfully!")

    print("Testing GET /terminal ...")
    r = client.get("/terminal")
    assert r.status_code == 200, f"Terminal page failed: {r.status_code}"
    assert 'Sona Ai Terminal' in r.text, "Terminal title missing from terminal.html"
    assert '/static/terminal.css' in r.text, "terminal.css missing"
    assert '/static/terminal.js' in r.text, "terminal.js missing"
    print("✅ Standalone /terminal page loads successfully!")

    print("Testing GET /api/health ...")
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["terminal"] == "online"
    print("✅ /api/health returns online!")

    print("Testing GET /api/universe ...")
    r = client.get("/api/universe")
    assert r.status_code == 200
    assert "AAPL" in r.json()["universe"]
    print("✅ /api/universe returns ticker universe!")

    print("Testing GET /api/mkts ...")
    r = client.get("/api/mkts")
    assert r.status_code == 200
    data = r.json()
    assert "market_indices" in data and len(data["market_indices"]) > 0
    assert "watchlist" in data and len(data["watchlist"]) > 0
    assert "macro_strip" in data
    print("✅ /api/mkts returns indices and macro strip!")

    print("Testing GET /api/quote/AAPL ...")
    r = client.get("/api/quote/AAPL?range=1Y")
    assert r.status_code == 200
    qdata = r.json()
    assert qdata["quote"]["ticker"] == "AAPL"
    assert len(qdata["candles"]) > 0
    print("✅ /api/quote/AAPL returns cached price and 1Y candles!")

    print("Testing GET /api/eco ...")
    r = client.get("/api/eco")
    assert r.status_code == 200
    edata = r.json()
    assert len(edata["yield_curve"]) > 0
    print("✅ /api/eco returns FRED yield curve!")

    print("\n" + "="*60)
    print("🎉 ALL 7 INTEGRATION TESTS PASSED 100%!")
    print("="*60)

if __name__ == "__main__":
    test_routes()
