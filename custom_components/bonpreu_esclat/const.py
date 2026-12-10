DOMAIN = "bonpreu_esclat"
VERSION = "0.5.1"
# Bump when ocr.py or parse.py changes: receipts that failed the sum check are read again.
PARSER = 1

# Bonpreu's app
APP = "https://app.bonpreu.cat"
API = f"{APP}/api"
REALM = f"{APP}/keycloak/realms/bonpreu/"
OIDC = f"{REALM}protocol/openid-connect"
CLIENT_ID = "appMobileNew"
REDIRECT = "cat.bonpreuesclat://oauth/callback"

# Bonpreu's online shop
SITEMAP = "https://www.compraonline.bonpreuesclat.cat/sitemaps/sitemap-products-part1.xml"
