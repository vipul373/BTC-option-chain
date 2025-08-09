import requests

# Example: BTC options for expiry 2025-08-15
underlying = "BTC"
expiry = "15-08-2025"

url = f"https://api.india.delta.exchange/v2/tickers?contract_types=call_options,put_options&underlying_asset_symbols={underlying}&expiry_date={expiry}"

headers = {
    "Accept": "application/json"
}

response = requests.get(url, headers=headers)

if response.status_code == 200:
    data = response.json()
    print(data)
else:
    print("Error:", response.status_code, response.text)# Auto-refresh BTC option chain (fixed: only BTC, strike present, no ETH mix)
import time, re
import requests
import pandas as pd
from google.colab import auth
from google.auth import default
import gspread
from gspread_dataframe import set_with_dataframe

# === Authenticate once (Colab) ===
auth.authenticate_user()
creds, _ = default()
gc = gspread.authorize(creds)

# === Your Google Sheet ID (from the link you gave) ===
sheet_id = "1gRjiFYnRdSd1wEt0WPbG0-7IuM8q9bOetYjfo98O9LM"
worksheet = gc.open_by_key(sheet_id).sheet1

# === API endpoint (use your correct endpoint / params) ===
url = "https://api.india.delta.exchange/v2/tickers?contract_types=call_options,put_options&underlying=BTC&expiry=15-08-2025"
headers = {"Accept": "application/json"}

def parse_strike_from_text(text):
    if not text:
        return None
    t = text.replace(',', '')
    m = re.search(r'(\d{2,}(?:\.\d+)?)', t)   # look for a number with 2+ digits
    if m:
        try:
            return float(m.group(1))
        except:
            return None
    return None

def fetch_and_push():
    try:
        r = requests.get(url, headers=headers, timeout=15)
        r.raise_for_status()
        data = r.json()
        results = data.get('result', []) or []

        rows = []
        for item in results:
            # try common keys for underlying/instrument
            underlying = (item.get('underlying') or item.get('underlying_symbol')
                          or item.get('underlyingAsset') or "")
            instrument = (item.get('instrument_name') or item.get('symbol') or "")

            # Ensure it's BTC only
            if underlying:
                if 'BTC' not in str(underlying).upper():
                    continue
            else:
                # fallback: check instrument text
                if 'BTC' not in instrument.upper():
                    continue

            # strike_price may be present or not
            strike = item.get('strike_price')
            if strike is None:
                strike = parse_strike_from_text(instrument)

            if strike is None:
                # skip if we can't determine strike
                continue

            # contract type normalization
            ct_raw = (item.get('contract_type') or item.get('contractType') or item.get('type') or "")
            ct = ct_raw.lower()
            if 'call' in ct:
                contract_type = 'call'
            elif 'put' in ct:
                contract_type = 'put'
            else:
                # try detect in instrument name
                if 'C' in instrument.split('-') or 'CALL' in instrument.upper():
                    contract_type = 'call'
                elif 'P' in instrument.split('-') or 'PUT' in instrument.upper():
                    contract_type = 'put'
                else:
                    contract_type = ct_raw.lower()

            greeks = item.get('greeks') or {}
            rows.append({
                'strike_price': float(strike),
                'contract_type': contract_type,
                'spot_price': item.get('spot_price') or item.get('underlying_price'),
                'delta': greeks.get('delta'),
                'theta': greeks.get('theta'),
                'gamma': greeks.get('gamma'),
                'vega': greeks.get('vega'),
                'volume': item.get('volume'),
                'oi': item.get('oi') or item.get('open_interest')
            })

        df = pd.DataFrame(rows)
        if df.empty:
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] No BTC option data found in response.")
            return

        # Aggregate by strike and contract_type to remove duplicate rows (take last / sum volume)
        agg_funcs = {
            'spot_price': 'last',
            'delta': 'last',
            'theta': 'last',
            'gamma': 'last',
            'vega': 'last',
            'volume': 'sum',
            'oi': 'last'
        }
        grouped = df.groupby(['strike_price', 'contract_type']).agg(agg_funcs).reset_index()

        # Separate call & put, rename columns with prefix, then merge on strike_price
        calldf = grouped[grouped['contract_type']=='call'].copy()
        putdf  = grouped[grouped['contract_type']=='put'].copy()

        calldf = calldf.rename(columns={
            'spot_price':'call_spot', 'delta':'call_delta', 'theta':'call_theta',
            'gamma':'call_gamma', 'vega':'call_vega', 'volume':'call_volume', 'oi':'call_oi'
        }).drop(columns=['contract_type'])

        putdf = putdf.rename(columns={
            'spot_price':'put_spot', 'delta':'put_delta', 'theta':'put_theta',
            'gamma':'put_gamma', 'vega':'put_vega', 'volume':'put_volume', 'oi':'put_oi'
        }).drop(columns=['contract_type'])

        merged = pd.merge(calldf, putdf, on='strike_price', how='outer').sort_values('strike_price').reset_index(drop=True)

        # Optional: Put strike_price as first column (already is)
        # Clear sheet and push
        worksheet.clear()
        set_with_dataframe(worksheet, merged, include_index=False)
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Sheet updated — rows: {len(merged)}")

    except Exception as e:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Error:", e)

# === Run every 60 seconds ===
try:
    while True:
        fetch_and_push()
        time.sleep(60)
except KeyboardInterrupt:
    print("Stopped by user.")
