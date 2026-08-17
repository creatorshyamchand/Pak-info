import os
import re
import time
import json
import requests
from flask import Flask, request, Response, jsonify
from bs4 import BeautifulSoup

app = Flask(__name__)

# -------------------------
# Config
# -------------------------
TARGET_BASE = os.getenv("TARGET_BASE", "https://pakistandatabase.com")
TARGET_PATH = os.getenv("TARGET_PATH", "/databases/sim.php")
ALLOW_UPSTREAM = True
MIN_INTERVAL = float(os.getenv("MIN_INTERVAL", "1.0"))
LAST_CALL = {"ts": 0.0}

# --- Your custom copyright and disclaimer ---
COPYRIGHT_HANDLE = "@nexxonhackers"
DEVELOPER_NAME = "CREATOR SHYAMCHAND"
DISCLAIMER = f"This is Developed by {DEVELOPER_NAME} Only For Educational Purposes. Don't mis-use it."

# -------------------------
# Helpers
# -------------------------
def is_mobile(value: str) -> bool:
    return bool(re.fullmatch(r"92\d{9,12}", (value or "").strip()))

def is_cnic(value: str) -> bool:
    return bool(re.fullmatch(r"\d{13}", (value or "").strip()))

def classify_query(value: str):
    v = value.strip()
    if is_mobile(v):
        return "mobile", v
    if is_cnic(v):
        return "cnic", v
    raise ValueError("Invalid query. Use mobile with country code (92...) or CNIC (13 digits).")

def rate_limit_wait():
    now = time.time()
    elapsed = now - LAST_CALL["ts"]
    if elapsed < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - elapsed)
    LAST_CALL["ts"] = time.time()

def fetch_upstream(query_value: str):
    if not ALLOW_UPSTREAM:
        raise PermissionError("Upstream fetching disabled.")
    rate_limit_wait()
    session = requests.Session()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": TARGET_BASE.rstrip("/") + "/",
    }
    url = TARGET_BASE.rstrip("/") + TARGET_PATH
    data = {"search_query": query_value}
    try:
        resp = session.post(url, headers=headers, data=data, timeout=20)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        return str(e)

def parse_table(html: str):
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", {"class": "api-response"}) or soup.find("table")
    if not table: return []
    tbody = table.find("tbody")
    if not tbody: return []
    results = []
    for tr in tbody.find_all("tr"):
        cols = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(cols) >= 3:
            results.append({
                "mobile": cols[0],
                "name": cols[1],
                "cnic": cols[2],
                "address": cols[3] if len(cols) > 3 else "",
            })
    return results

def make_response_object(query, qtype, results):
    return {
        "status": "success",
        "query": query,
        "query_type": qtype,
        "results_count": len(results),
        "results": results,
        "credits": {
            "handle": COPYRIGHT_HANDLE,
            "developer": DEVELOPER_NAME,
            "disclaimer": DISCLAIMER
        }
    }

def respond_json(obj, pretty=False):
    indent = 2 if pretty else None
    return Response(
        json.dumps(obj, indent=indent, ensure_ascii=False),
        mimetype="application/json"
    )

# -------------------------
# Routes
# -------------------------
@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "api_name": "Pakistan Number Info API",
        "developer": DEVELOPER_NAME,
        "handle": COPYRIGHT_HANDLE,
        "disclaimer": DISCLAIMER,
        "usage": {
            "endpoint": "/pak",
            "method": "GET",
            "parameters": {
                "number": "Pakistan mobile number with country code (e.g., 923323312487)"
            },
            "example": "https://demoapi.vercel.app/pak?number=923323312487"
        }
    })

@app.route("/pak", methods=["GET"])
def pak_lookup():
    """Main endpoint for Pakistan number lookup"""
    pretty = request.args.get("pretty") in ("1", "true")
    
    # Get number parameter
    number = request.args.get("number")
    
    if not number:
        return respond_json({
            "error": "Number parameter is required",
            "usage": "https://demoapi.vercel.app/pak?number=923323312487",
            "credits": {
                "handle": COPYRIGHT_HANDLE,
                "developer": DEVELOPER_NAME
            }
        }, pretty), 400

    try:
        # Validate and format the number
        # Remove any non-digit characters
        cleaned_number = re.sub(r'\D', '', number)
        
        # If number doesn't start with 92, assume it's a local number and add country code
        if not cleaned_number.startswith('92'):
            if cleaned_number.startswith('0'):
                cleaned_number = '92' + cleaned_number[1:]
            else:
                cleaned_number = '92' + cleaned_number
        
        # Classify and process
        qtype, normalized = classify_query(cleaned_number)
        html = fetch_upstream(normalized)
        results = parse_table(html)
        
        response = {
            "status": "success",
            "number": number,
            "processed_number": normalized,
            "query_type": qtype,
            "results_count": len(results),
            "results": results,
            "credits": {
                "handle": COPYRIGHT_HANDLE,
                "developer": DEVELOPER_NAME,
                "disclaimer": DISCLAIMER
            }
        }
        
        return respond_json(response, pretty)
    
    except ValueError as ve:
        return respond_json({
            "error": str(ve),
            "credits": {
                "handle": COPYRIGHT_HANDLE,
                "developer": DEVELOPER_NAME
            }
        }, pretty), 400
    
    except Exception as e:
        return respond_json({
            "error": str(e),
            "credits": {
                "handle": COPYRIGHT_HANDLE,
                "developer": DEVELOPER_NAME
            }
        }, pretty), 500

# Keep the original /api/lookup endpoint for backward compatibility
@app.route("/api/lookup", methods=["GET", "POST"])
def api_lookup():
    pretty = request.args.get("pretty") in ("1", "true")
    
    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or {}
        q = data.get("query")
    else:
        q = request.args.get("query")

    if not q:
        return respond_json({"error": "Query parameter is missing"}, pretty), 400

    try:
        qtype, normalized = classify_query(q)
        html = fetch_upstream(normalized)
        results = parse_table(html)
        return respond_json(make_response_object(normalized, qtype, results), pretty)
    except Exception as e:
        return respond_json({"error": str(e)}, pretty), 500

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return jsonify({
        "error": "Endpoint not found",
        "available_endpoints": ["/", "/pak", "/api/lookup"],
        "usage": "/pak?number=923323312487",
        "credits": {
            "handle": COPYRIGHT_HANDLE,
            "developer": DEVELOPER_NAME
        }
    }), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        "error": "Internal server error",
        "credits": {
            "handle": COPYRIGHT_HANDLE,
            "developer": DEVELOPER_NAME
        }
    }), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
