"""Google sign-in. Secrets live in a private folder on this computer, never in the repo."""
import json
import os
import tempfile
from pathlib import Path

from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from oauthlib.oauth2 import OAuth2Error

from .errors import COMMAND, LOGIN_HINT, ConnectorError

DEFAULT_CHANNEL = "UCTE3-WPqW6aUz8f_8H6UvBw"  # The Giggle Galaxy
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def channel_id():
    return os.environ.get("YOUTUBE_CHANNEL_ID") or DEFAULT_CHANNEL


def home():
    path = Path(os.environ.get("YOUTUBE_CONNECTOR_HOME") or "~/.config/youtube-connector").expanduser()
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def write_private(path, text):
    """Write atomically, readable only by this user."""
    # mkstemp gives each writer its own file (mode 0600), so threads that save at the same time cannot clash.
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def token_path():
    return home() / "token.json"


def secret_path():
    return home() / "client_secret.json"


def import_secret(source):
    """Copy the JSON file downloaded from Google Cloud into the private folder."""
    try:
        text = Path(source).expanduser().read_text(encoding="utf-8")
        data = json.loads(text)
    except (OSError, ValueError) as e:
        raise ConnectorError(f"Cannot read {source}: {type(e).__name__}") from None
    if "installed" not in data:
        raise ConnectorError("This is not a Desktop app client. In Google Cloud, create an OAuth client of type Desktop app.")
    write_private(secret_path(), text)


def login():
    if not secret_path().exists():
        raise ConnectorError(f"No Google client file yet. Run: {COMMAND} login --client-secret ~/Downloads/client_secret_XXXX.json")
    flow = InstalledAppFlow.from_client_secrets_file(str(secret_path()), SCOPES)
    try:
        creds = flow.run_local_server(port=0, prompt="consent")
    except Warning:  # raised when a permission was left unticked
        raise ConnectorError("Not every permission was ticked. Sign in again and tick them all.") from None
    except OAuth2Error as e:
        raise ConnectorError(f"Google sign-in did not finish ({e.error}). Try again.") from None
    me = build("youtube", "v3", credentials=creds, cache_discovery=False).channels().list(part="snippet", mine=True).execute()
    items = me.get("items", [])
    if not any(c["id"] == channel_id() for c in items):
        found = ", ".join(c["snippet"]["title"] for c in items) or "no channel"
        raise ConnectorError(f"That sign-in is for {found}, not the expected channel ({channel_id()}). "
                             "Nothing was saved. Try again and pick the right channel.")
    write_private(token_path(), creds.to_json())
    return next(c["snippet"]["title"] for c in items if c["id"] == channel_id())


def credentials():
    if not token_path().exists():
        raise ConnectorError("Not signed in to YouTube yet. " + LOGIN_HINT)
    try:
        creds = Credentials.from_authorized_user_file(str(token_path()))
        if not creds.valid:
            creds.refresh(Request())
            write_private(token_path(), creds.to_json())
    except TransportError:
        raise ConnectorError("Cannot reach Google. Check the internet connection.") from None
    except (RefreshError, ValueError):
        raise ConnectorError("The YouTube sign-in has expired. " + LOGIN_HINT) from None
    return creds


def service(name):
    """A fresh client each time: Google's HTTP client cannot be shared between threads."""
    version = {"youtube": "v3", "youtubeAnalytics": "v2"}[name]
    return build(name, version, credentials=credentials(), cache_discovery=False)
