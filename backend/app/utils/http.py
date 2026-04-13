import httpx
import ssl

# This is your global "Windows-safe" client
# It handles the SSL issues and sets a consistent timeout
async_client = httpx.AsyncClient(
    timeout=15.0,
    verify=False,  # Bypasses the Windows certificate issues globally
    limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
    follow_redirects=True
)

def get_wss_context():
    """Returns a SSL context that bypasses verification for WebSockets."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx