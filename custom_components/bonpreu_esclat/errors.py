"""What can go wrong when talking to Bonpreu."""


class AuthError(Exception):
    """The refresh token no longer works."""


class ApiError(Exception):
    """Bonpreu could not be reached or answered something unexpected."""


class CaptchaError(Exception):
    """Bonpreu wants a captcha: only a browser sign-in works."""
