"""One-time Bonpreu sign-in. Opens Bonpreu's login page, catches the app redirect, saves only the token.

Run: python tools/bonpreu_login.py
Your password is typed on Bonpreu's page; this script never sees it. Token goes to .bonpreu_token (never commit or print it).
"""
import base64, hashlib, json, pathlib, secrets, sys, tempfile, time, urllib.parse, urllib.request, webbrowser, winreg

SCHEME, CLIENT = "cat.bonpreuesclat", "appMobileNew"
REDIRECT = f"{SCHEME}://oauth/callback"
OIDC = "https://app.bonpreu.cat/keycloak/realms/bonpreu/protocol/openid-connect"
KEY = rf"Software\Classes\{SCHEME}"
CALLBACK = pathlib.Path(tempfile.gettempdir()) / "bonpreu_callback.txt"
TOKEN = pathlib.Path(__file__).resolve().parent.parent / ".bonpreu_token"


def register():
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Bonpreu login")
        winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY + r"\shell\open\command") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{sys.executable}" "{pathlib.Path(__file__).resolve()}" --callback "%1"')


def unregister():
    for sub in (r"\shell\open\command", r"\shell\open", r"\shell", ""):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY + sub)
        except FileNotFoundError:
            pass


def main():
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(16)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    CALLBACK.unlink(missing_ok=True)
    register()
    try:
        webbrowser.open(f"{OIDC}/auth?" + urllib.parse.urlencode({
            "client_id": CLIENT, "redirect_uri": REDIRECT, "response_type": "code", "state": state,
            "scope": "openid email profile offline_access", "code_challenge": challenge, "code_challenge_method": "S256"}))
        print("Browser opened. Sign in to Bonpreu, then allow it to open Python. Waiting up to 5 minutes...", flush=True)
        end = time.time() + 300
        q = None
        while time.time() < end:
            if CALLBACK.exists():
                got = urllib.parse.urlparse(CALLBACK.read_text(encoding="utf-8").strip())
                CALLBACK.unlink()
                q = dict(urllib.parse.parse_qsl(got.query))
                if q.get("state") == state:
                    break
                q = None
            time.sleep(0.3)
    finally:
        unregister()
        CALLBACK.unlink(missing_ok=True)
    if not q or "code" not in q:
        sys.exit(f"Sign-in did not finish: {(q or {}).get('error', 'timed out')}")
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "client_id": CLIENT, "code": q["code"],
                                   "redirect_uri": REDIRECT, "code_verifier": verifier}).encode()
    tok = json.load(urllib.request.urlopen(f"{OIDC}/token", body, timeout=20))
    TOKEN.write_text(json.dumps({"refresh_token": tok["refresh_token"]}), encoding="utf-8")
    left = tok.get("refresh_expires_in")
    print("Signed in. Token saved.")
    print("Long-lived token lasts:", "no fixed end date" if left == 0 else f"{left / 86400:.1f} days" if left else "not stated",
          "| short token:", tok.get("expires_in"), "s | scope:", tok.get("scope"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--callback"] and len(sys.argv) == 3:
        CALLBACK.write_text(sys.argv[2], encoding="utf-8")
    else:
        main()
