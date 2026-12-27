"""Exceptions for the Xtra integration."""


class XtraAuthError(Exception):
    """Authentication error."""


class XtraApiError(Exception):
    """API error."""


class XtraIncompleteDataError(XtraApiError):
    """Raised when the API returns 204 or incomplete/empty data."""
