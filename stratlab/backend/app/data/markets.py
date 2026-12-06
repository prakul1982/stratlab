"""The markets StratLab knows about. `provider` names the data source that serves a
market; a market without one is shown as coming soon.

India's hours are the cash market's. The finer timetable (stocks with derivatives stop continuous trading at 15:15
for the closing auction, futures and options trade to 15:40) is data/sessions.py, which the paper engines read."""

MARKETS = [
    {"id": "IN", "name": "India", "venues": "NSE and BSE", "currency": "INR", "symbol": "₹",
     "tz": "Asia/Kolkata", "hours": {"open": "09:15", "close": "15:30", "days": "Mon–Fri",
                                    "note": "From 7 Dec 2026: stocks with derivatives trade to 15:30, then the closing auction "
                                            "to 15:45 (orders 15:31 to 15:40); futures and options to 15:45 (index contracts on their "
                                            "expiry day to 15:30)"},          # the auction's end as data/sessions.py TIMES has it
     "what": "Stocks, indices, F&O", "costs": "STT, stamp duty, GST", "provider": "kite", "brokerage": 20},
    {"id": "CRYPTO", "name": "Crypto", "venues": "Spot pairs, priced in USD", "currency": "USD", "symbol": "₿",
     "tz": "UTC", "hours": {"open": None, "close": None, "days": "Every day, 24 hours"},
     "what": "BTC, ETH and hundreds of pairs", "costs": "0.1% exchange fee each way", "provider": "coinbase",
     "brokerage": 0},
    {"id": "US", "name": "United States", "venues": "NYSE and NASDAQ", "currency": "USD", "symbol": "$",
     "tz": "America/New_York", "hours": {"open": "09:30", "close": "16:00", "days": "Mon–Fri",
                                         # mkt147: 23/5 trading on Nasdaq and NYSE Arca from 6 Dec 2026; StratLab's prices,
                                         # closes and paper fills stay on the regular session
                                         "note": "Regular session. Since 7 Dec 2026 Nasdaq and NYSE Arca also trade overnight "
                                                 "(Sun 21:00 to Fri 20:00 New York time); prices here are the regular session's"},
     "what": "Stocks, ETFs", "costs": "Commission, SEC and FINRA fees", "provider": "yahoo", "brokerage": 0},
    {"id": "UK", "name": "United Kingdom", "venues": "London Stock Exchange", "currency": "GBP", "symbol": "£",
     "tz": "Europe/London", "hours": {"open": "08:00", "close": "16:30", "days": "Mon–Fri"},
     "what": "Stocks, ETFs", "costs": "0.5% stamp duty on share buys", "provider": "yahoo", "brokerage": 0},
    {"id": "EU", "name": "Europe", "venues": "Xetra and Euronext", "currency": "EUR", "symbol": "€",
     "tz": "Europe/Berlin", "hours": {"open": "09:00", "close": "17:30", "days": "Mon–Fri"},
     "what": "Stocks, ETFs", "costs": "Commission", "provider": "yahoo", "brokerage": 0},
    {"id": "JP", "name": "Japan", "venues": "Tokyo Stock Exchange", "currency": "JPY", "symbol": "¥",
     "tz": "Asia/Tokyo", "hours": {"open": "09:00", "close": "15:30", "days": "Mon–Fri"},
     "what": "Stocks, ETFs", "costs": "Commission", "provider": "yahoo", "brokerage": 0},
    {"id": "FX", "name": "Forex", "venues": "Major and minor pairs", "currency": "USD", "symbol": "€$",
     "tz": "UTC", "hours": {"open": None, "close": None, "days": "24 hours, Mon–Fri"},
     "what": "EUR/USD, USD/JPY, GBP/USD…", "costs": "Spread", "provider": "yahoo", "brokerage": 0},
    {"id": "MCX", "name": "Indian commodities", "venues": "MCX futures", "currency": "INR", "symbol": "₹Au",
     "tz": "Asia/Kolkata", "hours": {"open": "09:00", "close": "23:30", "days": "Mon–Fri"},
     "what": "Gold, silver, crude oil, natural gas, copper, zinc, aluminium, lead (futures, in whole lots)",
     "costs": "CTT 0.01% on sells, MCX fees, stamp duty, GST", "provider": "kite", "brokerage": 20},
    {"id": "CDS", "name": "Indian currency futures", "venues": "NSE currency derivatives", "currency": "INR", "symbol": "₹$",
     "tz": "Asia/Kolkata", "hours": {"open": "09:00", "close": "17:00", "days": "Mon–Fri"},
     "what": "USD/INR, EUR/INR, GBP/INR and JPY/INR futures, and EUR/USD, GBP/USD and USD/JPY (profit in dollars or yen); front month, whole lots",
     "costs": "No STT; exchange fees, stamp duty, GST", "provider": "kite", "brokerage": 20},
    {"id": "CMDTY", "name": "Global commodities", "venues": "CME, NYMEX, COMEX, ICE futures", "currency": "USD", "symbol": "$Au",
     "tz": "America/New_York", "hours": {"open": None, "close": None, "days": "Nearly 24 hours, Sun–Fri"},
     "what": "Gold, silver, platinum, copper, WTI and Brent crude, natural gas, grains, softs (front-month futures, per unit)",
     "costs": "Spread and commission, about 0.02% a side", "provider": "yahoo", "brokerage": 0},
    {"id": "CSV", "name": "Your own data", "venues": "Upload a CSV of candles", "currency": None, "symbol": "+",
     "tz": "UTC", "hours": None, "what": "Any instrument, any timeframe", "costs": "Brokerage you set",
     "provider": "csv", "brokerage": 0},
]

BY_ID = {m["id"]: m for m in MARKETS}
