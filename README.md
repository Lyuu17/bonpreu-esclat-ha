# Bonpreu Esclat for Home Assistant

Unofficial. Not affiliated with Bonpreu Esclat, and it can stop working whenever they change their app.

- Downloads your Bonpreu/Esclat receipts (in store and online) every 6 hours.
- Tracks what each product costs over time.
- Adds a dashboard card to search past products and the online catalog, and add them to a to-do list. Products show today's online price and offers.
- Adds up the list, offers included, and fills your online cart with it. It never places an order.

## Install

1. HACS → three dots → Custom repositories → add this repository as type **Integration**, then download it and restart Home Assistant.
2. Settings → Devices & services → Add integration → **Bonpreu Esclat**, and sign in with your Bonpreu email and password, then the PIN it emails you. They are used once to get a token and are not saved.
3. To add someone else, use Add integration again with their account. Everyone then sees all receipts and prices together, and each person gets their own spending sensor. Rename an account in Home Assistant to change the name shown.
4. Add the card to a dashboard:

```yaml
type: custom:bonpreu-esclat-card
entity: todo.shopping_list
```

For the list itself, with quantities, a total and the cart button:

```yaml
type: custom:bonpreu-esclat-list-card
entity: todo.shopping_list
```

If you added your account before version 0.6, or signed in with a token, open the integration's three dots → **Reconfigure** once to connect the cart.

If Bonpreu asks for a captcha, run `python tools/bonpreu_login.py` on a Windows PC instead. You sign in on Bonpreu's own page, and the script saves a token to `.bonpreu_token`: choose "Use a token" in Home Assistant, paste the `refresh_token` value and delete the file.

## Privacy

Home Assistant keeps the sign-in tokens, dates, stores, products, prices and totals. It never stores your password or the receipt images. The tokens give access to your Bonpreu account: treat them like a password. If you open Home Assistant over plain `http://`, your password crosses your local network unencrypted during sign-in.

## Limits

- Everyone who can open your Home Assistant can see all the receipts. Removing an account deletes its receipts from Home Assistant.
- Prices, offers and the cart use the server behind Bonpreu's supermarket app, which is not meant for this. Bonpreu could block it.
- Today's prices and offers are the online shop's. The total is an estimate: Bonpreu decides the real one in the cart. Savings packs and loyalty card bonuses are shown but not counted.
- Everyone who can open your Home Assistant can add to the connected carts.
- Receipts shorten names, so some products on the list are a best guess. The cart button marks those before adding anything.
- Online receipts show one total discount, so tracked prices are before discounts.
- Fresh food without kg on the receipt can look like a price change. Tick "Sold by weight" on the card.
- The same product can have different names online and in store. Use "Same product as…" on the card.
- A receipt whose lines do not add up to its total is left out of the price history.

## Product list

`custom_components/bonpreu_esclat/products.json` says which shop product (id and name) a shortened receipt name is. Corrections and additions are welcome. Only ids and names go in it: no prices, dates or stores.

## Tests

Every change runs the integration inside a real Home Assistant against a pretend Bonpreu (`tests/`). Once a week the same tests run against the newest Home Assistant, and another check looks at Bonpreu's public sign-in page and catalog to spot changes on their side.

## Thanks

How the online shop works was learned from [aleixsb/bonpreu-ha](https://github.com/aleixsb/bonpreu-ha) (MIT).
