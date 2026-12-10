# Bonpreu Esclat for Home Assistant

Unofficial. Not affiliated with Bonpreu Esclat, and it can stop working whenever they change their app.

- Downloads your Bonpreu/Esclat receipts (in store and online) every 6 hours.
- Tracks what each product costs over time.
- Adds a dashboard card to search past products and the online catalog, and add them to a to-do list. Products you bought before carry their last price.

## Install

1. HACS → three dots → Custom repositories → add this repository as type **Integration**, then download it and restart Home Assistant.
2. Settings → Devices & services → Add integration → **Bonpreu Esclat**, and sign in with your Bonpreu email and password, then the PIN it emails you. They are used once to get a token and are not saved.
3. To add someone else, use Add integration again with their account. Everyone then sees all receipts and prices together, and each person gets their own spending sensor. Rename an account in Home Assistant to change the name shown.
4. Add the card to a dashboard:

```yaml
type: custom:bonpreu-esclat-card
entity: todo.shopping_list
```

For the list itself, with quantities and a total:

```yaml
type: custom:bonpreu-esclat-list-card
entity: todo.shopping_list
```

If Bonpreu asks for a captcha, run `python tools/bonpreu_login.py` on a Windows PC instead. You sign in on Bonpreu's own page, and the script saves a token to `.bonpreu_token`: choose "Use a token" in Home Assistant, paste the `refresh_token` value and delete the file.

## Privacy

Home Assistant keeps the token, dates, stores, products, prices and totals. It never stores your password or the receipt images. The token gives access to your Bonpreu account: treat it like a password. If you open Home Assistant over plain `http://`, your password crosses your local network unencrypted during sign-in.

## Limits

- Everyone who can open your Home Assistant can see all the receipts. Removing an account deletes its receipts from Home Assistant.
- New products have no price: Bonpreu's app does not give one, and the online shop blocks automated visits to its product pages.
- Online receipts show one total discount, so tracked prices are before discounts.
- Fresh food without kg on the receipt can look like a price change. Tick "Sold by weight" on the card.
- The same product can have different names online and in store. Use "Same product as…" on the card.
- A receipt whose lines do not add up to its total is left out of the price history.

## Tests

Every change runs the integration inside a real Home Assistant against a pretend Bonpreu (`tests/`). Once a week the same tests run against the newest Home Assistant, and another check looks at Bonpreu's public sign-in page and catalog to spot changes on their side.
