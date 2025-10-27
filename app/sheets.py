from .config import get_settings

settings = get_settings()
_client = None
_sheets = {}


def _enabled(): return bool(settings.GOOGLE_SHEETS_ENABLED)


def _client_ensure():
    global _client
    if _client: return _client
    import gspread
    from google.oauth2.service_account import Credentials
    scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    creds = Credentials.from_service_account_file(settings.GOOGLE_SHEETS_CREDENTIALS_JSON, scopes=scopes)
    _client = gspread.authorize(creds)
    return _client


def _sheet(name: str):
    if name in _sheets: return _sheets[name]
    sh = _client_ensure().open(settings.GOOGLE_SHEETS_SPREADSHEET).worksheet(name)
    _sheets[name] = sh
    return sh


def append_row(sheet_name: str, row):
    if not _enabled(): return False
    _sheet(sheet_name).append_row(list(row))
    return True
