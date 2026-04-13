"""
Application-level exceptions.

These are raised by service layer and caught by route handlers,
which convert them to proper FastAPI HTTP responses.
"""


class ShipmentNotFoundError(Exception):
    """
    Raised when a shipment_id cannot be resolved from Supabase.
    Route handlers catch this and return HTTP 404.
    """
    def __init__(self, shipment_id: str):
        self.shipment_id = shipment_id
        super().__init__(f"Shipment '{shipment_id}' not found.")


class DatabaseUnavailableError(Exception):
    """
    Raised when the Supabase client is not configured or unreachable.
    Route handlers catch this and return HTTP 503.
    """
    def __init__(self, detail: str = "Database connection is unavailable."):
        super().__init__(detail)


class PipelineError(Exception):
    """
    Raised when the assessment pipeline encounters an unrecoverable error
    that is NOT related to missing shipment data.
    """
    def __init__(self, detail: str):
        super().__init__(detail)
