import os
from dotenv import load_dotenv
from supabase import create_client, Client, ClientOptions

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError("SUPABASE_URL or SUPABASE_KEY is not set")

supabase_client: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

_service_role_client: Client | None = None

def get_supabase_client() -> Client:
    return supabase_client

def get_service_role_client() -> Client:
    """Return a Supabase client authenticated with the service_role key (bypasses RLS)."""
    global _service_role_client
    if _service_role_client is not None:
        return _service_role_client

    if not SUPABASE_SERVICE_ROLE_KEY:
        raise RuntimeError("SUPABASE_SERVICE_ROLE_KEY is not set")

    _service_role_client = create_client(
        SUPABASE_URL,
        SUPABASE_SERVICE_ROLE_KEY,
        options=ClientOptions(
            auto_refresh_token=False,
            persist_session=False,
        ),
    )
    return _service_role_client