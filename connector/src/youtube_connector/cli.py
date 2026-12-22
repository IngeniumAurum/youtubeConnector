"""Command line: sign in, check, and run the server."""
import argparse
import json
import sys
from pathlib import Path

from googleapiclient.errors import HttpError

from . import __version__, auth
from .errors import ConnectorError, describe_http_error


def main():
    p = argparse.ArgumentParser(prog="youtube-connector")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command")
    sub.add_parser("serve", help="run the MCP server (Claude starts this itself)")
    login = sub.add_parser("login", help="sign in to Google in your browser")
    login.add_argument("--client-secret", metavar="FILE", help="the JSON file from Google Cloud, needed the first time")
    sub.add_parser("check", help="test the connection")
    sub.add_parser("logout", help="delete the saved sign-in from this computer")
    sub.add_parser("config", help="print the settings for the Claude desktop app")
    a = p.parse_args()
    try:
        if a.command in (None, "serve"):
            from .server import server
            server.run("stdio")
        elif a.command == "login":
            if a.client_secret:
                auth.import_secret(a.client_secret)
            print(f"Signed in to {auth.login()}.")
        elif a.command == "check":
            from . import api
            print(json.dumps(api.channel(), ensure_ascii=False, indent=2))
        elif a.command == "logout":
            auth.token_path().unlink(missing_ok=True)
            print("Sign-in deleted from this computer. To remove access fully: https://myaccount.google.com/connections")
        elif a.command == "config":
            command = str(Path(sys.executable).parent / "youtube-connector")
            print(json.dumps({"mcpServers": {"youtube": {"command": command, "args": ["serve"]}}}, indent=2))
    except ConnectorError as e:
        sys.exit(str(e))
    except HttpError as e:
        sys.exit(describe_http_error(e))
    except KeyboardInterrupt:
        sys.exit(130)
