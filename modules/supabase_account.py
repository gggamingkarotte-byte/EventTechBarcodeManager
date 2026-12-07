import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


class SupabaseRequestError(RuntimeError):
    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


class SupabaseAccountClient:
    def __init__(
        self,
        project_url: str,
        public_key: str,
        session: dict | None = None,
        timeout: int = 20,
    ):
        self.project_url = project_url.rstrip("/")
        self.public_key = public_key.strip()
        self.timeout = timeout
        self.session = self._normalize_session(session) if session else None
        self.user = None
        self.profile = None

        parsed_url = urlsplit(self.project_url)
        if (
            parsed_url.scheme != "https"
            or not parsed_url.hostname
            or parsed_url.username
            or parsed_url.password
        ):
            raise ValueError("Die Supabase-Projektadresse muss mit https:// beginnen.")
        if not self.public_key:
            raise ValueError("Der öffentliche Supabase-Key fehlt.")

    @staticmethod
    def _normalize_session(value: dict) -> dict:
        if not isinstance(value, dict):
            raise ValueError("Die gespeicherte Supabase-Sitzung ist ungültig.")
        access_token = value.get("access_token")
        refresh_token = value.get("refresh_token")
        try:
            expires_at = float(value["expires_at"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Die gespeicherte Supabase-Sitzung ist unvollständig.") from exc
        if not isinstance(access_token, str) or not access_token:
            raise ValueError("Die gespeicherte Supabase-Sitzung enthält kein Zugriffstoken.")
        if not isinstance(refresh_token, str) or not refresh_token:
            raise ValueError("Die gespeicherte Supabase-Sitzung enthält kein Erneuerungstoken.")
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expires_at": expires_at,
        }

    def _request(
        self,
        path: str,
        method: str = "GET",
        body=None,
        access_token: str | None = None,
        extra_headers: dict | None = None,
    ):
        headers = {"apikey": self.public_key}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        headers.update(extra_headers or {})
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = Request(
            f"{self.project_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                payload = {"message": raw}
            raise SupabaseRequestError(
                exc.code, self._error_message(payload, exc.code)
            ) from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError(f"Supabase ist nicht erreichbar: {exc}") from exc
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Supabase hat eine ungültige JSON-Antwort zurückgegeben.") from exc

    @staticmethod
    def _error_message(payload, status: int) -> str:
        if isinstance(payload, dict):
            message = (
                payload.get("msg")
                or payload.get("message")
                or payload.get("error_description")
                or payload.get("error")
            )
            if message:
                return str(message)
        return f"Supabase antwortete mit HTTP {status}."

    def _auth_request(self, path: str, body: dict, access_token: str | None = None, method: str = "POST"):
        return self._request(
            f"/auth/v1/{path}",
            method=method,
            body=body,
            access_token=access_token,
        )

    def sign_up(self, email: str, password: str):
        email = email.strip()
        if not email or "@" not in email:
            raise ValueError("Bitte gib eine gültige E-Mail-Adresse ein.")
        if len(password) < 12:
            raise ValueError("Das Passwort muss mindestens 12 Zeichen lang sein.")
        result = self._auth_request("signup", {"email": email, "password": password})
        user = result.get("user") if isinstance(result, dict) else None
        if not user or not user.get("id"):
            raise RuntimeError("Supabase hat kein Konto zurückgegeben.")
        identities = user.get("identities")
        if identities == []:
            raise RuntimeError(
                "Das Konto konnte nicht angelegt werden. Prüfe die Adresse oder melde dich mit einem bestehenden Konto an."
            )
        return result

    def sign_in(self, email: str, password: str):
        email = email.strip()
        if not email or not password:
            raise ValueError("E-Mail und Passwort müssen ausgefüllt sein.")
        response = self._auth_request(
            "token?grant_type=password",
            {"email": email, "password": password},
        )
        if not isinstance(response, dict) or not response.get("access_token"):
            raise RuntimeError("Supabase hat keine gültige Anmeldung zurückgegeben.")
        self.session = self._normalize_session({
            "access_token": response.get("access_token"),
            "refresh_token": response.get("refresh_token"),
            "expires_at": response.get("expires_at") or (
                time.time() + float(response.get("expires_in") or 3600)
            ),
        })
        try:
            self.verify_approved()
        except Exception:
            self.clear_session()
            raise
        return self.session_payload()

    def sign_out(self):
        if self.session:
            try:
                self._auth_request(
                    "logout",
                    {},
                    access_token=self._valid_access_token(),
                )
            finally:
                self.clear_session()
        else:
            self.clear_session()

    def change_password(self, email: str, current_password: str, new_password: str):
        if len(new_password) < 12:
            raise ValueError("Das neue Passwort muss mindestens 12 Zeichen lang sein.")
        if new_password == current_password:
            raise ValueError("Das neue Passwort muss sich vom aktuellen unterscheiden.")
        response = self._auth_request(
            "token?grant_type=password",
            {"email": email.strip(), "password": current_password},
        )
        if not isinstance(response, dict) or not response.get("access_token"):
            raise RuntimeError("Supabase hat keine gültige Anmeldung zurückgegeben.")
        self.session = self._normalize_session({
            "access_token": response.get("access_token"),
            "refresh_token": response.get("refresh_token"),
            "expires_at": response.get("expires_at") or (
                time.time() + float(response.get("expires_in") or 3600)
            ),
        })
        self.verify_approved()
        self._authorized_request(
            "/auth/v1/user",
            method="PUT",
            body={"password": new_password},
        )
        return self.session_payload()

    def list_pending_users(self):
        self.verify_approved()
        if self.profile.get("role") != "admin":
            raise RuntimeError("Nur ein freigegebener Administrator darf Konten verwalten.")
        result = self._authorized_request(
            "/rest/v1/rpc/eventtech_web_list_pending_users",
            method="POST",
            body={},
        )
        if not isinstance(result, list):
            raise RuntimeError("Supabase hat eine ungültige Kontenliste zurückgegeben.")
        return result

    def set_user_approval(self, user_id: str, approved: bool):
        self.verify_approved()
        if self.profile.get("role") != "admin":
            raise RuntimeError("Nur ein freigegebener Administrator darf Konten verwalten.")
        result = self._authorized_request(
            "/rest/v1/rpc/eventtech_web_set_user_approval",
            method="POST",
            body={"p_user_id": user_id, "p_approved": bool(approved)},
        )
        return result

    def session_payload(self):
        return {
            "session": dict(self.session) if self.session else None,
            "user": dict(self.user) if self.user else None,
            "profile": dict(self.profile) if self.profile else None,
        }

    def clear_session(self):
        self.session = None
        self.user = None
        self.profile = None

    def _refresh_session(self):
        if not self.session or not self.session.get("refresh_token"):
            self.clear_session()
            raise RuntimeError("Die Sitzung ist abgelaufen. Bitte melde dich erneut an.")
        try:
            response = self._auth_request(
                "token?grant_type=refresh_token",
                {"refresh_token": self.session["refresh_token"]},
            )
            if not isinstance(response, dict) or not response.get("access_token"):
                raise RuntimeError("Supabase hat keine gültige Sitzung zurückgegeben.")
            self.session = self._normalize_session({
                "access_token": response.get("access_token"),
                "refresh_token": response.get("refresh_token"),
                "expires_at": response.get("expires_at") or (
                    time.time() + float(response.get("expires_in") or 3600)
                ),
            })
        except SupabaseRequestError as exc:
            if exc.status in (400, 401, 403):
                self.clear_session()
            raise

    def _valid_access_token(self):
        if not self.session:
            raise RuntimeError("Bitte melde dich mit einem freigegebenen Supabase-Konto an.")
        if self.session["expires_at"] < time.time() + 45:
            self._refresh_session()
        return self.session["access_token"]

    def _authorized_request(
        self,
        path: str,
        method: str = "GET",
        body=None,
        extra_headers: dict | None = None,
        retry: bool = True,
    ):
        token = self._valid_access_token()
        try:
            return self._request(
                path,
                method=method,
                body=body,
                access_token=token,
                extra_headers=extra_headers,
            )
        except SupabaseRequestError as exc:
            if exc.status == 401 and retry:
                self._refresh_session()
                return self._authorized_request(
                    path,
                    method=method,
                    body=body,
                    extra_headers=extra_headers,
                    retry=False,
                )
            raise

    def verify_approved(self):
        self._valid_access_token()
        self.user = self._authorized_request("/auth/v1/user")
        if not isinstance(self.user, dict) or not self.user.get("id"):
            self.clear_session()
            raise RuntimeError("Supabase hat kein gültiges Benutzerprofil zurückgegeben.")
        rows = self._authorized_request(
            "/rest/v1/eventtech_web_profiles"
            f"?select=status,role&user_id=eq.{quote(str(self.user['id']), safe='')}"
        )
        if not isinstance(rows, list) or not rows:
            self.clear_session()
            raise RuntimeError(
                "Für dein Konto fehlt das Freigabeprofil. Bitte die Supabase-Migration für die Adminfreigabe prüfen."
            )
        self.profile = rows[0]
        if self.profile.get("status") != "approved":
            message = (
                "Dein Konto wartet noch auf die Freigabe durch den Admin."
                if self.profile.get("status") == "pending"
                else "Dein Konto wurde nicht freigegeben. Bitte den Admin kontaktieren."
            )
            self.clear_session()
            raise RuntimeError(message)
        return self.session_payload()

    def pull(self) -> list[dict]:
        self.verify_approved()
        records = []
        page_size = 1000
        for start in range(0, 100001, page_size):
            end = start + page_size - 1
            request_path = (
                "/rest/v1/sync_records?select=id,entity_type,data,revision,deleted&order=id"
            )
            page = self._authorized_request(
                request_path,
                extra_headers={"Range-Unit": "items", "Range": f"{start}-{end}"},
            )
            if not isinstance(page, list):
                raise RuntimeError("Supabase hat ein unerwartetes Sync-Datenformat zurückgegeben.")
            records.extend(page)
            if len(page) < page_size:
                return records
        raise RuntimeError("Der Cloud-Datenbestand überschreitet das Synchronisierungslimit.")

    def push(self, changes: list[dict]) -> list[dict]:
        self.verify_approved()
        conflicts = []
        for offset in range(0, len(changes), 200):
            result = self._authorized_request(
                "/rest/v1/rpc/eventtech_web_apply_sync",
                method="POST",
                body={"p_changes": changes[offset:offset + 200]},
            )
            if not isinstance(result, dict):
                raise RuntimeError("Supabase hat eine ungültige Sync-Antwort zurückgegeben.")
            chunk_conflicts = result.get("conflicts", [])
            if not isinstance(chunk_conflicts, list):
                raise RuntimeError("Supabase hat ungültige Sync-Konflikte zurückgegeben.")
            conflicts.extend(chunk_conflicts)
        return conflicts
