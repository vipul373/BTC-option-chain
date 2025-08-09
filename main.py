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
    print("Error:", response.status_code, response.text)