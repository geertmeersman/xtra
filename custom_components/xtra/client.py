"""Client for the Xtra (Colruyt Group) website API."""

from datetime import datetime
import json
import logging
import re
import urllib.parse

import aiohttp

from .const import (
    BFF_BASE_URL,
    PROFIEL_BASE_URL,
    ROUTE_GIFT_CARDS,
    ROUTE_RECEIPTS,
    ROUTE_ROOT,
)
from .exceptions import XtraApiError, XtraAuthError, XtraIncompleteDataError

_LOGGER = logging.getLogger(__name__)

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36",
    "Accept-Language": "nl-BE,nl;q=0.9",
    "DNT": "1",
    "sec-ch-ua": '"Chromium";v="158", "Not.A/Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
}


def _redact_url(url: str) -> str:
    """Return scheme + host + path without query string or fragment."""
    if not url:
        return ""
    parsed = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


class XtraClient:
    """Client for the Xtra website API using session-based auth."""

    def __init__(
        self,
        hass,
        username: str,
        password: str,
        session_bff: str = None,
        session: str = None,
    ) -> None:
        """Initialize the Xtra client."""
        self.hass = hass
        self.username = username
        self.password = password
        self._session_bff = session_bff
        self._session = session
        self._http: aiohttp.ClientSession = None
        self._b2c_cookies: dict = {}

    async def _get_http(self) -> aiohttp.ClientSession:
        """Return the aiohttp session, creating it if needed."""
        if self._http is None or self._http.closed:
            self._http = aiohttp.ClientSession(
                headers=BROWSER_HEADERS,
                cookie_jar=aiohttp.DummyCookieJar(),
            )
        return self._http

    def _extract_cookies(self, response: aiohttp.ClientResponse) -> None:
        for header in response.headers.getall("Set-Cookie", []):
            parts = header.split(";")
            kv = parts[0].strip()
            if "=" in kv:
                k, v = kv.split("=", 1)
                self._b2c_cookies[k.strip()] = v.strip()

    def _b2c_cookie_header(self) -> str:
        """Return all B2C cookies as a Cookie header string."""
        return "; ".join(f"{k}={v}" for k, v in self._b2c_cookies.items())

    def _cookie_header(self) -> str:
        """Return session cookies as a Cookie header string."""
        parts = []
        if self._session:
            parts.append(f"__session={urllib.parse.unquote(self._session)}")
        if self._session_bff:
            parts.append(f"__session--bff={self._session_bff}")
        return "; ".join(parts)

    async def close(self) -> None:
        """Close the aiohttp session."""
        if self._http and not self._http.closed:
            await self._http.close()

    def get_session_cookies(self) -> dict:
        """Return current session cookies."""
        return {
            "session_bff": self._session_bff,
            "session": self._session,
            "b2c_cookies": self._b2c_cookies,
        }

    def set_b2c_cookies(self, cookies: dict) -> None:
        """Restore B2C SSO cookies from storage."""
        self._b2c_cookies = dict(cookies)

    # --- Login Flow ---

    async def start_login(self) -> dict:
        """Start the MFA login flow. Returns state needed for complete_login()."""
        http = await self._get_http()
        self._b2c_cookies = {}

        # Step 1: BFF /login - clean request, captures initial __session--bff with state/nonce
        bff_login_url = (
            f"{BFF_BASE_URL}/login?redirectUrl=https%3A%2F%2Fwww.mijnxtra.be%2Fhome"
        )
        async with http.get(
            bff_login_url, allow_redirects=False, headers={"Accept": "text/html"}
        ) as resp:
            authorize_url = resp.headers.get("Location", "")
            # Capture initial __session--bff (contains BFF state/nonce for callback validation)
            for cookie_header in resp.headers.getall("Set-Cookie", []):
                if "__session--bff=" in cookie_header:
                    val = cookie_header.split("__session--bff=")[1].split(";")[0]
                    self._b2c_cookies["__session--bff"] = val

        if not authorize_url or "login.myxtra.be" not in authorize_url:
            raise XtraAuthError(
                f"Could not get authorize URL from BFF (got: {_redact_url(authorize_url)!r})"
            )

        # Step 2: Load B2C login page
        async with http.get(authorize_url, headers={"Accept": "text/html"}) as resp:
            self._extract_cookies(resp)
            html = await resp.text()
            login_url = str(resp.url)

        m = re.search(r"var SETTINGS = ({.*?});", html, re.DOTALL)
        if not m:
            raise XtraAuthError("Could not parse B2C login page")
        s = json.loads(m.group(1))
        csrf, trans_id, tenant_path, policy, api = (
            s["csrf"],
            s["transId"],
            s["hosts"]["tenant"],
            s["hosts"]["policy"],
            s["api"],
        )

        # Step 3: Submit credentials
        payload = urllib.parse.urlencode(
            {
                "request_type": "RESPONSE",
                "signInName": self.username,
                "password": self.password,
            }
        )
        async with http.post(
            f"https://login.myxtra.be{tenant_path}/SelfAsserted?tx={trans_id}&p={policy}",
            data=payload,
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "X-CSRF-TOKEN": csrf,
                "Referer": login_url,
                "Origin": "https://login.myxtra.be",
                "Cookie": self._b2c_cookie_header(),
            },
        ) as resp:
            self._extract_cookies(resp)
            body = await resp.text()
            try:
                result = json.loads(body) if body.strip() else {"status": "200"}
            except json.JSONDecodeError:
                result = {"status": "200"}
            if result.get("status") not in ("200", 200):
                raise XtraAuthError(f"Credential error: {result}")

        # Step 4: Load MFA page
        confirmed_url = (
            f"https://login.myxtra.be{tenant_path}/api/{api}/confirmed"
            f"?rememberMe=false&csrf_token={urllib.parse.quote(csrf)}&tx={trans_id}&p={policy}"
        )
        async with http.get(
            confirmed_url,
            headers={"Accept": "text/html", "Cookie": self._b2c_cookie_header()},
        ) as resp:
            self._extract_cookies(resp)
            mfa_html = await resp.text()
            mfa_url = str(resp.url)

        m2 = re.search(r"var SETTINGS = ({.*?});", mfa_html, re.DOTALL)
        m_uv = re.search(r"var UV_PHONE = ({.*?});", mfa_html, re.DOTALL)
        if not m2 or not m_uv:
            raise XtraAuthError("Could not parse MFA page")
        s2 = json.loads(m2.group(1))
        uv = json.loads(m_uv.group(1))

        csrf2, trans_id2, tenant_path2, policy2, api2 = (
            s2["csrf"],
            s2["transId"],
            s2["hosts"]["tenant"],
            s2["hosts"]["policy"],
            s2["api"],
        )
        verify_url = (
            f"https://login.myxtra.be{tenant_path2}/{api2}?tx={trans_id2}&p={policy2}"
        )
        phone_id = uv["PhoneNumbers"][0]["Id"]
        masked_phone = uv["PhoneNumbers"][0]["MaskedNumber"]

        # Step 5: Request SMS
        sms_payload = urllib.parse.urlencode(
            {
                "request_type": "VERIFICATION_REQUEST",
                "auth_type": "onewaysms",
                "id": str(phone_id),
            }
        )
        async with http.post(
            verify_url,
            data=sms_payload,
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "X-CSRF-TOKEN": csrf2,
                "Referer": mfa_url,
                "Origin": "https://login.myxtra.be",
                "Cookie": self._b2c_cookie_header(),
            },
        ) as resp:
            self._extract_cookies(resp)
            body = await resp.text()
            try:
                sms_result = json.loads(body) if body.strip() else {"status": "200"}
            except json.JSONDecodeError:
                sms_result = {"status": "200"}
            if sms_result.get("status") not in ("200", 200):
                if sms_result.get("status") in ("448", 448):
                    raise XtraAuthError("sms_rate_limit")
                raise XtraAuthError(f"SMS request failed: {sms_result}")

        _LOGGER.info("SMS sent")  # phone number omitted to avoid logging PII
        return {
            "csrf2": csrf2,
            "trans_id2": trans_id2,
            "tenant_path2": tenant_path2,
            "policy2": policy2,
            "api2": api2,
            "mfa_url": mfa_url,
            "verify_url": verify_url,
            "masked_phone": masked_phone,
        }

    async def complete_login(self, sms_code: str, login_state: dict) -> None:
        """Complete login with SMS code. Updates session cookies."""
        http = await self._get_http()

        csrf2 = login_state["csrf2"]
        trans_id2 = login_state["trans_id2"]
        tenant_path2 = login_state["tenant_path2"]
        policy2 = login_state["policy2"]
        api2 = login_state["api2"]
        mfa_url = login_state["mfa_url"]
        verify_url = login_state["verify_url"]

        # Validate SMS code
        val_payload = urllib.parse.urlencode(
            {
                "request_type": "VALIDATION_REQUEST",
                "verification_code": sms_code,
            }
        )
        async with http.post(
            verify_url,
            data=val_payload,
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "X-CSRF-TOKEN": csrf2,
                "Referer": mfa_url,
                "Origin": "https://login.myxtra.be",
                "Cookie": self._b2c_cookie_header(),
            },
        ) as resp:
            self._extract_cookies(resp)
            body = await resp.text()
            try:
                val_result = json.loads(body) if body.strip() else {"status": "200"}
            except json.JSONDecodeError:
                val_result = {"status": "200"}
            if val_result.get("status") not in ("200", 200):
                raise XtraAuthError(f"Invalid SMS code: {val_result}")

        # Follow redirect chain to bff.mijnxtra.be/callback
        confirmed_url = (
            f"https://login.myxtra.be{tenant_path2}/api/{api2}/confirmed"
            f"?rememberMe=false&csrf_token={urllib.parse.quote(csrf2)}"
            f"&tx={trans_id2}&p={policy2}"
        )
        current_url = confirmed_url
        bff_callback_url = None
        for _ in range(20):
            async with http.get(
                current_url,
                allow_redirects=False,
                headers={
                    "Accept": "text/html",
                    "Referer": "https://login.myxtra.be/",
                    "Cookie": self._b2c_cookie_header(),
                },
            ) as resp:
                self._extract_cookies(resp)
                location = resp.headers.get("Location", "")
                if resp.status in (301, 302, 303, 307, 308):
                    if not location.startswith("http"):
                        location = f"https://{urllib.parse.urlparse(current_url).netloc}{location}"
                    if "bff.mijnxtra.be/callback" in location and "code=" in location:
                        bff_callback_url = location
                        break
                    current_url = location
                else:
                    break

        if not bff_callback_url:
            raise XtraAuthError("Could not get BFF callback URL")

        # Call BFF callback with initial __session--bff so BFF can validate its state/nonce
        initial_session_bff = self._b2c_cookies.get("__session--bff", "")
        async with http.get(
            bff_callback_url,
            allow_redirects=False,
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": "https://login.myxtra.be/",
                "Cookie": (
                    f"__session--bff={initial_session_bff}"
                    if initial_session_bff
                    else ""
                ),
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Site": "cross-site",
                "Upgrade-Insecure-Requests": "1",
            },
        ) as resp:
            _LOGGER.debug("BFF callback status: %s", resp.status)
            for cookie_header in resp.headers.getall("Set-Cookie", []):
                if "__session--bff=" in cookie_header:
                    val = cookie_header.split("__session--bff=")[1].split(";")[0]
                    self._session_bff = val
                    self._b2c_cookies["__session--bff"] = val

        if not self._session_bff:
            raise XtraAuthError("No __session--bff cookie received")

        # Silent flow: profiel /login -> B2C authorize (SSO) -> profiel callback
        async with http.get(
            f"{PROFIEL_BASE_URL}/login",
            allow_redirects=False,
            headers={"Accept": "text/html", "Cookie": self._b2c_cookie_header()},
        ) as resp:
            self._extract_cookies(resp)
            authorize_url = resp.headers.get("Location", "")
            _LOGGER.debug(
                "profiel /login -> %s -> %s", resp.status, _redact_url(authorize_url)
            )

        if authorize_url and "login.myxtra.be" in authorize_url:
            async with http.get(
                authorize_url,
                allow_redirects=False,
                headers={"Accept": "text/html", "Cookie": self._b2c_cookie_header()},
            ) as resp:
                self._extract_cookies(resp)
                callback_url = resp.headers.get("Location", "")
                _LOGGER.debug(
                    "B2C authorize -> %s -> %s", resp.status, _redact_url(callback_url)
                )

            if (
                resp.status == 302
                and "profiel.mijnxtra.be/callback" in callback_url
                and "code=" in callback_url
            ):
                _LOGGER.debug("profiel callback URL: %s", _redact_url(callback_url))
                cookie_str = self._b2c_cookie_header()
                _LOGGER.debug(
                    "profiel callback cookies: %s", list(self._b2c_cookies.keys())
                )
                # Follow manually like xtra_combined.py - aiohttp DummyCookieJar doesn't handle redirects
                current = callback_url
                for _ in range(5):
                    async with http.get(
                        current,
                        allow_redirects=False,
                        headers={
                            "Accept": "text/html",
                            "Referer": "https://login.myxtra.be/",
                            "Cookie": cookie_str,
                            "Sec-Fetch-Dest": "document",
                            "Sec-Fetch-Mode": "navigate",
                            "Sec-Fetch-Site": "cross-site",
                            "Upgrade-Insecure-Requests": "1",
                        },
                    ) as resp:
                        self._extract_cookies(resp)
                        loc = resp.headers.get("Location", "")
                        _LOGGER.debug(
                            "profiel callback step -> %s loc=%s",
                            resp.status,
                            _redact_url(loc),
                        )
                        for ch in resp.headers.getall("Set-Cookie", []):
                            if "__session=" in ch and "__session--bff" not in ch:
                                val = ch.split("__session=")[1].split(";")[0]
                                self._session = urllib.parse.unquote(val)
                                self._b2c_cookies["__session"] = val
                                _LOGGER.debug("Got __session!")
                        if resp.status not in (301, 302, 303, 307, 308):
                            break
                        if not loc.startswith("http"):
                            loc = f"https://profiel.mijnxtra.be{loc}"
                        current = loc
            else:
                _LOGGER.warning("Silent flow failed (status=%s)", resp.status)

        # Step-up to unlock data routes
        if self._session:
            await self._do_stepup()

        _LOGGER.info(
            "Login successful, session_bff=%s, session=%s",
            bool(self._session_bff),
            bool(self._session),
        )

    async def _get_session_cookie(self, http: aiohttp.ClientSession) -> None:
        """Get __session cookie via silent B2C flow using SSO cookies."""
        async with http.get(
            f"{PROFIEL_BASE_URL}/login",
            allow_redirects=False,
            headers={"Accept": "text/html", "Cookie": self._b2c_cookie_header()},
        ) as resp:
            self._extract_cookies(resp)
            authorize_url = resp.headers.get("Location", "")
            _LOGGER.debug(
                "profiel /login -> %s -> %s", resp.status, _redact_url(authorize_url)
            )

        if not authorize_url or "login.myxtra.be" not in authorize_url:
            _LOGGER.warning("No B2C URL from profiel /login")
            return

        async with http.get(
            authorize_url,
            allow_redirects=False,
            headers={"Accept": "text/html", "Cookie": self._b2c_cookie_header()},
        ) as resp:
            self._extract_cookies(resp)
            callback_url = resp.headers.get("Location", "")
            _LOGGER.debug(
                "B2C authorize -> %s -> %s", resp.status, _redact_url(callback_url)
            )

        if (
            resp.status != 302
            or "profiel.mijnxtra.be/callback" not in callback_url
            or "code=" not in callback_url
        ):
            _LOGGER.warning(
                "Silent flow failed (status=%s, loc=%s)",
                resp.status,
                _redact_url(callback_url),
            )
            return

        async with http.get(
            callback_url,
            allow_redirects=False,
            headers={
                "Accept": "text/html",
                "Referer": "https://login.myxtra.be/",
                "Cookie": self._b2c_cookie_header(),
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Site": "cross-site",
                "Upgrade-Insecure-Requests": "1",
            },
        ) as resp:
            _LOGGER.debug("profiel callback -> %s", resp.status)
            for cookie_header in resp.headers.getall("Set-Cookie", []):
                if (
                    "__session=" in cookie_header
                    and "__session--bff" not in cookie_header
                ):
                    val = cookie_header.split("__session=")[1].split(";")[0]
                    self._session = urllib.parse.unquote(val)
                    self._b2c_cookies["__session"] = val
                    _LOGGER.debug("Got __session from profiel callback")

    # --- Step-up auth ---

    async def _do_stepup(self) -> None:
        """Perform step-up auth to unlock profiel.mijnxtra.be data routes."""
        http = await self._get_http()

        async with http.get(
            f"{PROFIEL_BASE_URL}/home?_data=root",
            headers={"Accept": "*/*", "Cookie": self._cookie_header()},
        ) as resp:
            stepup_url = resp.headers.get("x-remix-redirect", "")

        if not stepup_url or "stepup" not in stepup_url:
            _LOGGER.debug("No step-up required")
            return

        _LOGGER.debug("Performing step-up auth")
        async with http.get(
            stepup_url,
            headers={"Accept": "text/html", "Cookie": self._b2c_cookie_header()},
        ) as resp:
            self._extract_cookies(resp)
            html = await resp.text()

        m = re.search(r"var SETTINGS = ({.*?});", html, re.DOTALL)
        if not m:
            _LOGGER.warning("No SETTINGS in step-up page")
            return
        s = json.loads(m.group(1))
        csrf, trans_id, tenant_path, policy, api = (
            s["csrf"],
            s["transId"],
            s["hosts"]["tenant"],
            s["hosts"]["policy"],
            s["api"],
        )

        async with http.post(
            f"https://login.myxtra.be{tenant_path}/SelfAsserted?tx={trans_id}&p={policy}",
            data=urllib.parse.urlencode(
                {"request_type": "RESPONSE", "MfaMethod": "onewaysms"}
            ),
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "X-CSRF-TOKEN": csrf,
                "Referer": stepup_url,
                "Origin": "https://login.myxtra.be",
                "Cookie": self._b2c_cookie_header(),
            },
        ) as resp:
            self._extract_cookies(resp)

        confirmed_url = (
            f"https://login.myxtra.be{tenant_path}/api/{api}/confirmed"
            f"?rememberMe=false&csrf_token={urllib.parse.quote(csrf)}&tx={trans_id}&p={policy}"
        )
        current_url = confirmed_url
        callback_url = None
        for _ in range(20):
            async with http.get(
                current_url,
                allow_redirects=False,
                headers={"Accept": "text/html", "Cookie": self._b2c_cookie_header()},
            ) as resp:
                self._extract_cookies(resp)
                location = resp.headers.get("Location", "")
                if resp.status in (301, 302, 303, 307, 308):
                    if not location.startswith("http"):
                        location = f"https://{urllib.parse.urlparse(current_url).netloc}{location}"
                    if (
                        "profiel.mijnxtra.be/callback" in location
                        and "code=" in location
                    ):
                        callback_url = location
                        break
                    current_url = location
                else:
                    break

        if not callback_url:
            _LOGGER.warning("Step-up: no callback URL found")
            return

        async with http.get(
            callback_url,
            allow_redirects=False,
            headers={
                "Accept": "text/html",
                "Referer": "https://login.myxtra.be/",
                "Cookie": self._cookie_header(),
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Site": "cross-site",
                "Upgrade-Insecure-Requests": "1",
            },
        ) as resp:
            for cookie_header in resp.headers.getall("Set-Cookie", []):
                if (
                    "__session=" in cookie_header
                    and "__session--bff" not in cookie_header
                ):
                    val = cookie_header.split("__session=")[1].split(";")[0]
                    self._session = urllib.parse.unquote(val)
                    _LOGGER.debug("Step-up completed, got new __session")
                    return

        _LOGGER.warning("Step-up callback did not yield new __session")

    # --- Data fetching ---

    async def _fetch_remix(self, page: str, route: str) -> dict:
        http = await self._get_http()
        url = f"{PROFIEL_BASE_URL}/{page}?_data={urllib.parse.quote(route)}"
        try:
            async with http.get(
                url,
                headers={
                    "Accept": "*/*",
                    "Cookie": self._cookie_header(),
                    "Referer": f"{PROFIEL_BASE_URL}/{page}",
                },
            ) as resp:
                if resp.status in (401, 403):
                    raise XtraAuthError(f"Session expired (HTTP {resp.status})")
                if resp.status == 204:
                    _LOGGER.warning("HTTP 204 for %s - session may be incomplete", page)
                    raise XtraIncompleteDataError(f"HTTP 204 for {page}")
                if resp.status != 200:
                    raise XtraApiError(f"HTTP {resp.status} for {url}")
                return await resp.json(content_type=None)
        except aiohttp.ClientError as err:
            raise XtraApiError(f"Request failed: {err}") from err

    async def get_profile(self) -> dict:
        """Fetch profile data."""
        data = await self._fetch_remix("home", ROUTE_ROOT)
        return data.get("profile", {})

    async def get_receipts(self) -> dict:
        """Fetch receipts data."""
        data = await self._fetch_remix("receipts", ROUTE_RECEIPTS)
        return data.get("receiptsResponse", {})

    async def get_gift_cards(self) -> dict:
        """Fetch gift cards data."""
        data = await self._fetch_remix("gift-cards", ROUTE_GIFT_CARDS)
        return data.get("giftCards", {})

    async def get_data(self, previous: dict | None = None, force: bool = False) -> dict:
        """Fetch all data, using cache where possible."""
        prev = previous or {}
        prev_profile = prev.get("profile") or {}
        prev_receipts = prev.get("receipts") or {}
        prev_gift_cards = prev.get("gift_cards") or {}

        result = {"timestamp": prev.get("timestamp") or datetime.now().isoformat()}

        # After restart: __session may be expired, try silent flow first
        if not self._session:
            _LOGGER.debug("No __session, attempting silent flow")
            http = await self._get_http()
            await self._get_session_cookie(http)
        await self._do_stepup()

        # Profile: fetch once per day
        prev_ts = prev.get("timestamp", "")
        profile_age_hours = 0.0
        if prev_ts:
            try:
                age = datetime.now() - datetime.fromisoformat(prev_ts)
                profile_age_hours = age.total_seconds() / 3600
            except ValueError:
                pass

        if force or not prev_profile or profile_age_hours >= 24:
            try:
                profile = await self.get_profile()
                if profile:
                    result["profile"] = profile
                    result["timestamp"] = datetime.now().isoformat()
                else:
                    _LOGGER.warning("Empty profile response, keeping cached profile")
                    result["profile"] = prev_profile
            except XtraAuthError:
                raise
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Failed to fetch profile: %s", err)
                result["profile"] = prev_profile
        else:
            result["profile"] = prev_profile
            _LOGGER.debug("Profile cached (age %.1fh < 24h)", profile_age_hours)

        # Receipts: fetch only if count changed or no previous data
        try:
            receipts_data = await self._fetch_remix("receipts", ROUTE_RECEIPTS)
            receipts = receipts_data.get("receiptsResponse") or {}
            if not receipts:
                _LOGGER.warning("Empty receipts response, keeping cached receipts")
                result["receipts"] = prev_receipts
            else:
                new_count = receipts.get("totalCount")
                prev_count = prev_receipts.get("totalCount")
                if force or new_count != prev_count or not prev_receipts:
                    result["receipts"] = receipts
                    _LOGGER.debug(
                        "Receipts refreshed (count: %s -> %s)", prev_count, new_count
                    )
                else:
                    result["receipts"] = prev_receipts
                    _LOGGER.debug("Receipts cached (count unchanged: %s)", new_count)
        except XtraAuthError:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Failed to fetch receipts: %s", err)
            result["receipts"] = prev_receipts

        # Gift cards: fetch only if count changed or no previous data
        try:
            gc_data = await self._fetch_remix("gift-cards", ROUTE_GIFT_CARDS)
            gift_cards = gc_data.get("giftCards") or {}
            if not gift_cards:
                _LOGGER.warning("Empty gift cards response, keeping cached gift cards")
                result["gift_cards"] = prev_gift_cards
            else:
                new_gc_count = len(gift_cards.get("validGiftCards", []))
                prev_gc_count = len(prev_gift_cards.get("validGiftCards", []))
                if force or new_gc_count != prev_gc_count or not prev_gift_cards:
                    result["gift_cards"] = gift_cards
                    _LOGGER.debug(
                        "Gift cards refreshed (count: %s -> %s)",
                        prev_gc_count,
                        new_gc_count,
                    )
                else:
                    result["gift_cards"] = prev_gift_cards
                    _LOGGER.debug(
                        "Gift cards cached (count unchanged: %s)", new_gc_count
                    )
        except XtraAuthError:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Failed to fetch gift_cards: %s", err)
            result["gift_cards"] = prev_gift_cards

        return result
