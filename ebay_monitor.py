import requests
import time
from datetime import datetime, timedelta, timezone
import os
from dotenv import load_dotenv

load_dotenv()

token = os.getenv("token") # telegream bot token
CHAT_ID = os.getenv("CHAT_ID") 
EBAY_CLIENT_ID = os.getenv("EBAY_CLIENT_ID")
EBAY_CLIENT_SECRET = os.getenv("EBAY_CLIENT_SECRET")
EBAY_TOKEN = None   # token store
TOKEN_EXPIRY = 0    # timestamp for expiry 

POLL_INTERVAL = 45      # seconds
SEARCH_WINDOW = 1800     # seconds
CACHE_EXPIRY = 3600     # seconds

print("Client ID loaded:", bool(EBAY_CLIENT_ID))
print("Client Secret loaded:", bool(EBAY_CLIENT_SECRET))

## message  notifier for telegram
def notify(message, token):
    url = f"https://api.telegram.org/bot{token}/sendMessage" 

    response = requests.post(url, json={"chat_id": CHAT_ID, "text": message}, timeout=10)

    print(response.text)
    response.raise_for_status()  # Raise an exception if the request was unsuccessful


# token fetcher
def get_ebay_token():
    global EBAY_TOKEN, TOKEN_EXPIRY # global to reach outside
    # quick check to see if this still valid
    if EBAY_TOKEN and time.time() < TOKEN_EXPIRY:
        return EBAY_TOKEN

    url = "https://api.ebay.com/identity/v1/oauth2/token" # ebays oauth token endpoint

    response = requests.post(
        url,                                            # api endpoint were contacting
        auth=(EBAY_CLIENT_ID, EBAY_CLIENT_SECRET),      # our app id and secret
        data={                                          # we use data instead of json because ebays pauth expects form data
            "grant_type": "client_credentials",
            "scope": "https://api.ebay.com/oauth/api_scope"
        },
        timeout=10                                      # we wait for 10 seconds before timeout
    )


    response.raise_for_status()                         # raise an exception if the request was unsuccessful
    data = response.json()
    EBAY_TOKEN = data["access_token"]
    TOKEN_EXPIRY = time.time() + data["expires_in"] - 60 # 60 second buffer

    return EBAY_TOKEN

## searches 
SEARCHES = [
    {
        "query": "Nintendo Switch 2",
        "min_price": 100,
        "max_price": 330,
        "token": os.getenv("token")
    },
    {
        "query": "PS Vita",
        "min_price": 30,
        "max_price": 100,
        "token": os.getenv("token_monitor_2")
    }
]


def search_ebay_api(query, min_price, max_price):
    url = "https://api.ebay.com/buy/browse/v1/item_summary/search"
    start = datetime.now(timezone.utc) - timedelta(seconds=SEARCH_WINDOW)
    start = start.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    # header for ebay api req
    headers = {
        "Authorization": f"Bearer {get_ebay_token()}",
        "X-EBAY-C-MARKETPLACE-ID": "EBAY_GB",
    }
    # Search query
    params = {
        "q": query,
        "sort": "newlyListed",
        "limit": 50,
        "filter": (
            f"itemStartDate:[{start}],"
            f"price:[{min_price}..{max_price}],"
            "priceCurrency:GBP,"
            "buyingOptions:{FIXED_PRICE|BEST_OFFER|AUCTION},"
            "itemLocationCountry:GB"
        )
    }

    response = requests.get(url, headers=headers, params=params, timeout=10)
    response.raise_for_status()

    return response.json()

############# cache for short store
cache = {}

## loop for continious polling
# iterate and pull item from search ebay function whcih holds json payload
while True:
    for search in SEARCHES:
        try:
            data = search_ebay_api(
                    search=["query"], 
                    search=["min_price"], 
                    search=["max_price"]
                    )
            
            print(f"{datetime.now():%H:%M:%S} | {search['query']} | Found {data['total']} listings")

            # Add 20 minute cache
            cache = { 
                k: v for k, v in cache.items()
                if time.time() - v < CACHE_EXPIRY
            }

            for item in data.get("itemSummaries", []):
                item_id = item["itemId"]
                cache_key = (search["query"], item_id)
                if cache_key in cache:
                    print(f"Already notified: {item_id}")
                    continue # loop to skip if id in cache

                # Skip listings without valid price information
                price_data = item.get("price") or item.get("currentBidPrice") or {}

                if "value" not in price_data or "currency" not in price_data:
                    print(f"Skipping listing without price: {item_id}")
                    continue

                title = item["title"]
                price = price_data["value"]
                currency = price_data["currency"]
                url = item["itemWebUrl"]

                listed = item.get("itemCreationDate", "Unknown")

                detected = datetime.now(timezone.utc).isoformat()

                message = (
                    f"Title: {title}\n"
                    f"Price: {price} {currency}\n"
                    f"Listed: {listed}\n"
                    f"Detected: {detected}\n"
                    f"URL: {url}"
                )

                notify(message, search["token"]) # ensure right chat is being notified
                

                cache[cache_key] = time.time()

        except requests.exceptions.RequestException as e:
            print(f"API request failed: {type(e).__name__}")    # type() prints the class and .__name__ prints as string

    time.sleep(POLL_INTERVAL)  # Wait for the specified interval before the next poll