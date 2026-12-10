# Bonpreu Esclat for Home Assistant

Unofficial. Not affiliated with Bonpreu Esclat, and it can stop working whenever they change their app.

- Downloads your Bonpreu/Esclat receipts (in store and online) every 6 hours.
- Tracks what each product costs over time.
- Adds a dashboard card to search past products and the online catalog, and add them to a to-do list. Products you bought before carry their last price.

## Install

1. HACS → three dots → Custom repositories → add this repository as type **Integration**, then download it and restart Home Assistant.
2. On a Windows PC with Python, run `python tools/bonpreu_login.py`. You sign in on Bonpreu's own page; the script saves a token to `.bonpreu_token`.
3. Settings → Devices & services → Add integration → **Bonpreu Esclat**, and paste the `refresh_token` value. Delete the file afterwards.
4. Add the card to a dashboard:

```yaml
type: custom:bonpreu-esclat-card
entity: todo.shopping_list
```

## Privacy

Home Assistant keeps the token, dates, stores, products, prices and totals. It never stores your password or the receipt images. The token gives access to your Bonpreu account: treat it like a password.

## Limits

- New products have no price: the online shop blocks automated access to its product pages.
- Online receipts show one total discount, so tracked prices are before discounts.
- Fresh food without kg on the receipt can look like a price change. Tick "Sold by weight" on the card.
- The same product can have different names online and in store. Use "Same product as…" on the card.
- A receipt whose lines do not add up to its total is left out of the price history.
