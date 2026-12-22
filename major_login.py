import base64
import json
import os
import random
import re
import time
import uuid
from datetime import datetime, timezone

import httpx

from proto import (decrypt_block, encrypt_block, field_bytes, field_str,
                   field_varint, read_fields)

BD_IP = "103.109.214.211"
LOGIN_BASE = "https://loginbp.ppmainecoonghj.com"
CLIENT_SECRET = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"

# Guest accounts come from this external generator API only.
# There is no guest-account generation logic inside this project.
GUEST_GENERATOR_URL = os.environ.get(
    "GUEST_GENERATOR_URL", "https://guest-acc-generator-ob56.vercel.app/gen")
MAX_ACCOUNT_ATTEMPTS = 10
# Regions whose accounts live on the BP cluster (same cluster as BD).
# If BD generator accounts cannot log in, an account from any of these
# regions can still query a BD guild on the BP cluster.
BP_FALLBACK_REGIONS = ["PK", "SG", "ID", "TH", "TW"]

REGION_LANG = {"BD": "bn", "IND": "hi", "PK": "ur", "SG": "en", "ID": "id",
               "ME": "ar", "CIS": "ru", "TH": "th", "EU": "en", "US": "en",
               "SAC": "es", "LK": "en", "VN": "vi", "BR": "pt", "NA": "en",
               "TW": "zh", "NP": "ne"}
SUPPORTED_REGIONS = list(REGION_LANG)
REGION_IP = {"BD": BD_IP, "IND": "103.212.144.10", "PK": "110.37.224.15",
             "SG": "103.252.112.5", "ID": "103.10.66.12", "ME": "178.130.120.15"}
REGION_ALIASES = {"IN": "IND", "INDIA": "IND", "BANGLADESH": "BD", "PAKISTAN": "PK",
                  "BRAZIL": "BR", "SINGAPORE": "SG", "INDONESIA": "ID",
                  "THAILAND": "TH", "VIETNAM": "VN", "TAIWAN": "TW",
                  "EUROPE": "EU", "MENA": "ME", "LATAM": "SAC", "AMERICA": "US",
                  "NEPAL": "NP", "SRILANKA": "LK", "SRI LANKA": "LK"}
CLUSTER_CLIENT = {"BP": "https://clientbp.ppmainecoonghj.com",
                  "IND": "https://clientbp.freefireind.in",
                  "US": "https://client.us.freefiremobile.com"}

# Accounts from the generator API were registered with a full client
# profile, so MajorLogin must send the same full profile; a minimal
# login payload gets a "Protection Bypass" response for them.
REGIONAL_IPS = {
    "BD": ["103.145.210.140", "103.191.178.178", "103.191.179.228",
           "103.205.180.12", "103.108.144.50"],
    "IND": ["103.212.144.10", "49.36.128.45", "106.51.72.18", "117.211.89.20"],
    "ME": ["178.130.120.15", "82.167.12.33", "212.100.220.14"],
    "SG": ["103.252.112.5", "118.189.15.22", "165.225.112.44"],
    "ID": ["103.10.66.12", "180.252.88.19", "114.124.200.55"],
    "PK": ["110.37.224.15", "182.185.120.25"],
    "BR": ["177.54.144.10", "186.202.10.15"],
}
REGIONAL_AREAS = {
    "BD": [("Dhaka", "A"), ("Chittagong", "B"), ("Rajshahi", "C"),
           ("Sylhet", "E"), ("Khulna", "D")],
    "IND": [("Mumbai", "A"), ("Delhi", "B"), ("Bangalore", "C"),
            ("Kolkata", "D")],
    "ME": [("Riyadh", "A"), ("Dubai", "B"), ("Jeddah", "C"), ("Cairo", "D")],
    "SG": [("Singapore", "A")],
    "ID": [("Jakarta", "A"), ("Surabaya", "B"), ("Bandung", "C")],
    "PK": [("Karachi", "A"), ("Lahore", "B"), ("Islamabad", "C")],
    "BR": [("Sao Paulo", "A"), ("Rio de Janeiro", "B")],
}
VERCFG_SIGN = {"IND": "1.763c4ba554933976", "BD": "1.ca0297f5195a4bdf",
               "BR": "1.9346773058e02f4a"}
DEFAULT_VERCFG_SIGN = "1.ca0297f5195a4bdf"
GAME_VERSION = "1.135.3"
CLIENT_VERSION_CODE = "2019121229"
# Generator accounts were registered with a region-specific client version
# (BD/BR: 1.135.4, IND: 1.135.3). MajorLogin must send the version the
# account was registered with, otherwise Garena replies "Protection Bypass".
# The exact version is read dynamically from the generator account's JWT
# claims (client_version / client_version_code); this map is only a fallback.
REGION_GAME_VERSION = {"BD": "1.135.4", "BR": "1.135.4", "IND": "1.135.3"}

CLIENT_PROFILE = {
    8: "Android OS 10 / API-29 (QQ3A.200805.001/135998ea76)",
    9: "Handheld",
    12: 1666,
    13: 750,
    14: "400",
    15: "ARM64 FP ASIMD AES | 2304 | 8",
    16: 5602,
    17: "Adreno (TM) 618",
    18: "OpenGL ES 3.2 V@415.0 (GIT@29668c6, I386ada412e, 1599643163) (Date:09/09/20)",
    24: "Handheld",
    25: "Xiaomi POCO X3",
    57: "7428b253defc164018c604a1ebbfebdf",
    60: 107339,
    61: 98183,
    62: 2477,
    63: 673,
    64: 98311,
    65: 107339,
    66: 98311,
    67: 107339,
    74: "/data/app/com.dts.freefireth-cXks8_q21Wm61sLpm1Mwkw==/lib/arm64",
    77: "b8e0cd5e295eee42f5860d3c86e483dd|/data/app/com.dts.freefireth-cXks8_q21Wm61sLpm1Mwkw==/base.apk",
    90: "Mymensingh",
    91: "H",
    94: "KqsHTwUcsotzm7T5wpHoa7zprR/0nb96MPMDflVhet3xaqMVtM9nR8cyff0bn0DL/AqN+M57YFwW+60+kUocBgoAwICMqslgRX9NHghmHqoVcF9O",
    96: '{"cur_rate":[50,30,60,90,120],"support_etc2":false}',
    104: 25589,
    105: 1,
    106: "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|a4332cb1c1a84e51dd77441e4856ed5a",
    107: DEFAULT_VERCFG_SIGN,
}


def normalize_region(region):
    if not region:
        return None
    r = str(region).strip().upper()
    return r if r in REGION_LANG else REGION_ALIASES.get(r)


def cluster_of(region):
    if region == "IND":
        return "IND"
    return "US" if region in ("BR", "US", "SAC", "NA") else "BP"


class MajorLogin:
    JWT_REGEX = re.compile(rb"eyJ[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+")

    def __init__(self):
        for key in ("NO_PROXY", "no_proxy"):
            if key in os.environ:
                os.environ[key] = ",".join(
                    p for p in os.environ[key].split(",") if "[" not in p
                ) or "localhost,127.0.0.1"
        self.client = httpx.Client(
            limits=httpx.Limits(max_keepalive_connections=25, max_connections=60),
            timeout=httpx.Timeout(15.0, connect=5.0),
            verify=False,
        )
        self._sessions = {}

    def fetch_guest_accounts(self, region, count=10):
        """Get guest accounts from the external generator API.

        The generator is called with the region being tried, so the
        accounts match that region. Its pool is small and some pooled
        accounts no longer log in, so fetch several and de-duplicate:
        the caller tries each unique account until one logs in.
        Returns a list of (uid, password, game_version, version_code);
        never logs credentials. The game version is the one the account
        was registered with, read from its JWT claims.
        """
        try:
            r = self.client.get(GUEST_GENERATOR_URL,
                                params={"count": count, "region": region},
                                timeout=httpx.Timeout(30.0, connect=5.0))
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            raise RuntimeError(
                f"Guest generator API failed for region {region}: "
                f"{type(e).__name__}") from None
        raw_accounts = []
        if isinstance(data, dict):
            if data.get("status") not in (None, "success"):
                raise RuntimeError(
                    f"Guest generator API returned no account for region {region}.")
            accounts = data.get("accounts")
            if isinstance(accounts, list):
                raw_accounts = accounts
            elif data.get("uid"):
                raw_accounts = [data]
        elif isinstance(data, list):
            raw_accounts = data
        result = []
        seen = set()
        for account in raw_accounts:
            if not isinstance(account, dict):
                continue
            uid = account.get("uid") or account.get("account_id") or account.get("id")
            pwd = account.get("password") or account.get("pass") or account.get("pwd")
            if not uid or not pwd or str(uid) in seen:
                continue
            seen.add(str(uid))
            game_version, version_code = self._registered_version(account, region)
            result.append((str(uid), str(pwd), game_version, version_code))
        if not result:
            raise RuntimeError(
                f"Guest generator API returned no account for region {region}.")
        return result

    def fetch_guest_account(self, region):
        return self.fetch_guest_accounts(region, count=1)[0]

    @staticmethod
    def _registered_version(account, region):
        """Client version the generator account was registered with.

        Read dynamically from the account JWT claims when present
        (client_version / client_version_code), else fall back to the
        known per-region version.
        """
        version = REGION_GAME_VERSION.get(region, GAME_VERSION)
        code = CLIENT_VERSION_CODE
        token = account.get("jwt_token") or account.get("jwt") or ""
        if isinstance(token, str) and token.count(".") == 2:
            try:
                payload = token.split(".")[1]
                payload += "=" * (-len(payload) % 4)
                claims = json.loads(base64.urlsafe_b64decode(payload))
                if claims.get("client_version"):
                    version = str(claims["client_version"])
                if claims.get("client_version_code"):
                    code = str(claims["client_version_code"])
            except Exception:
                pass
        return version, code

    def _decode_login_packet(self, raw):
        candidates = [raw]
        unsealed = decrypt_block(raw)
        if unsealed:
            candidates.insert(0, unsealed)
        for chunk in candidates:
            for offset in range(0, min(len(chunk), 160) + 1):
                parsed = read_fields(chunk[offset:])
                token = parsed.get(8)
                if isinstance(token, bytes) and token.startswith(b"eyJ"):
                    url = parsed.get(10)
                    server_url = (bytes(url).decode("utf-8", "ignore").rstrip("/")
                                  if isinstance(url, (bytes, bytearray)) else "")
                    return token.decode("utf-8", errors="ignore"), server_url
            found = self.JWT_REGEX.search(chunk)
            if found:
                return found.group(0).decode("utf-8", errors="ignore"), ""
        raise RuntimeError(f"Unrecognized login payload ({len(raw)}B)")

    def _headers(self, region, host, auth="Bearer"):
        ip = REGION_IP.get(region, BD_IP)
        return {"User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
                "Accept": "*/*", "Accept-Encoding": "deflate, gzip",
                "Authorization": auth, "X-GA": "v1 1", "X-GA-SV": str(int(time.time())),
                "X-Forwarded-For": ip, "X-Real-IP": ip, "ReleaseVersion": "OB56",
                "Content-Type": "application/x-www-form-urlencoded",
                "X-Unity-Version": "2018.4.12f1", "Host": host}

    def _login_payload(self, oid, at, region, game_version=None, version_code=None):
        ip = random.choice(REGIONAL_IPS.get(region, [REGION_IP.get(region, BD_IP)]))
        city, state = random.choice(REGIONAL_AREAS.get(region, REGIONAL_AREAS["BD"]))
        fields = dict(CLIENT_PROFILE)
        fields[90] = city
        fields[91] = state
        fields[107] = VERCFG_SIGN.get(region, DEFAULT_VERCFG_SIGN)
        fields.update({
            3: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            4: "free fire",
            5: 1,
            7: game_version or REGION_GAME_VERSION.get(region, GAME_VERSION),
            11: "WIFI",
            19: f"Google|{uuid.uuid4()}",
            20: ip,
            21: REGION_LANG.get(region, "en"),
            22: str(oid),
            23: "4",
            26: region,
            29: str(at),
            30: 1,
            42: "WIFI",
            73: 2,
            76: 1,
            78: 3,
            79: 2,
            81: "64",
            83: version_code or CLIENT_VERSION_CODE,
            85: 3,
            86: "OpenGLES2",
            87: 4095,
            88: 4,
            92: random.randint(5000, 9000),
            93: "android",
            95: 111207,
            97: 1,
            98: 0,
            99: "4",
            100: "4",
            102: field_varint(8, 3602980918476556118),
        })
        body = b""
        for fid in sorted(fields):
            value = fields[fid]
            if isinstance(value, int):
                body += field_varint(fid, value)
            elif isinstance(value, bytes):
                body += field_bytes(fid, value)
            else:
                body += field_str(fid, str(value))
        return body

    def _major_login(self, oid, at, region, game_version=None, version_code=None):
        headers = self._headers(region, "loginbp.ppmainecoonghj.com")
        r = self.client.post(f"{LOGIN_BASE}/MajorLogin",
                             content=encrypt_block(self._login_payload(oid, at, region, game_version, version_code)),
                             headers=headers)
        jwt, server_url = self._decode_login_packet(r.content)
        return {"jwt": jwt, "server_url": server_url, "ts": time.time()}

    def _ensure_server_url(self, session, oid, at, region, game_version=None, version_code=None):
        if session.get("server_url"):
            return session
        try:
            self.client.post(f"{LOGIN_BASE}/ChooseRegion",
                             headers=self._headers(region, "loginbp.ppmainecoonghj.com",
                                                   f"Bearer {session['jwt']}"),
                             content=encrypt_block(field_str(1, region)))
        except Exception:
            pass
        again = self._major_login(oid, at, region, game_version, version_code)
        return again if again.get("server_url") else session

    def _grant(self, uid, pwd, region):
        ip = REGION_IP.get(region, BD_IP)
        body = (f"uid={uid}&password={pwd}&response_type=token&client_type=2"
                f"&client_secret={CLIENT_SECRET}&client_id=100067")
        headers = {"User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
                   "X-Forwarded-For": ip, "X-Real-IP": ip,
                   "Content-Type": "application/x-www-form-urlencoded"}
        last = ""
        for host in ("ffmconnect.live.gop.garenanow.com", "ffmconnect.ppmainecoonghj.com"):
            try:
                r = self.client.post(f"https://{host}/oauth/guest/token/grant",
                                     data=body, headers=headers).json()
                return str(r["access_token"]), str(r["open_id"])
            except Exception as e:
                last = type(e).__name__
        raise RuntimeError(f"guest grant failed: {last}")

    def login_guest(self, uid, pwd, region, game_version=None, version_code=None):
        at, oid = self._grant(uid, pwd, region)
        return self._ensure_server_url(
            self._major_login(oid, at, region, game_version, version_code),
            oid, at, region, game_version, version_code)

    def get_session(self, region="BD", force_refresh=False):
        now = time.time()
        cached = self._sessions.get(region)
        if not force_refresh and cached and (now - cached["ts"]) < 900:
            return cached
        # Some pooled generator accounts no longer log in, so try every
        # unique account the generator returns for this region (fetching
        # more batches if needed) until one works.
        last_error = None
        tried = 0
        while tried < MAX_ACCOUNT_ATTEMPTS:
            accounts = self.fetch_guest_accounts(region, count=10)
            fresh = [a for a in accounts if a[0] not in
                     getattr(self, "_dead_uids", set())]
            if not fresh:
                break
            for uid, pwd, game_version, version_code in fresh:
                if tried >= MAX_ACCOUNT_ATTEMPTS:
                    break
                tried += 1
                try:
                    session = self.login_guest(uid, pwd, region,
                                               game_version, version_code)
                    session["account_region"] = region
                    self._sessions[region] = session
                    return session
                except Exception as e:
                    last_error = e
                    if not hasattr(self, "_dead_uids"):
                        self._dead_uids = set()
                    self._dead_uids.add(uid)
                    continue
        raise RuntimeError(
            f"Could not log in with a generated guest account for region "
            f"{region} after {tried} attempts: {last_error}")
