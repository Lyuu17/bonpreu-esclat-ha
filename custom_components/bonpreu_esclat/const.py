DOMAIN = "bonpreu_esclat"
VERSION = "0.7.3"
# Bump when ocr.py or parse.py changes: receipts that failed the sum check are read again.
PARSER = 1

# Bonpreu's app
APP = "https://app.bonpreu.cat"
API = f"{APP}/api"
REALM = f"{APP}/keycloak/realms/bonpreu/"
OIDC = f"{REALM}protocol/openid-connect"
CLIENT_ID = "appMobileNew"
REDIRECT = "cat.bonpreuesclat://oauth/callback"

# Bonpreu's online shop. The key identifies the shop's app, not a person.
SHOP_API = "https://api.bpe.osp.tech/rocket-osp/"
SHOP_KEY = "su95KBXYOL67yMpPxwNH8Eu4iGLk4TT235I5P8S7"
SHOP_BANNER = "dcbcfd72-cf23-44a2-8e14-8a38edd645a3"
SHOP_WEB = "https://www.compraonline.bonpreuesclat.cat/"
SHOP_REDIRECT = "bonpreu-atm://login"
SITEMAP = "https://www.compraonline.bonpreuesclat.cat/sitemaps/sitemap-products-part1.xml"
