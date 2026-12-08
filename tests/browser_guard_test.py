import pytest
from packages.plugins._browser_ingestor import validate_target_url, detect_blocked_page


def test_validate_target_url_allows_public_https():
    assert validate_target_url("https://example.com/cti-report") == "https://example.com/cti-report"


@pytest.mark.parametrize("bad_url", [
    "file:///etc/passwd",
    "http://127.0.0.1:8000/admin",
    "http://169.254.169.254/latest/meta-data/",
    "http://10.0.0.5/internal",
    "javascript:alert(1)",
])
def test_validate_target_url_blocks_unsafe_schemes_and_private_ips(bad_url):
    with pytest.raises(ValueError):
        validate_target_url(bad_url)


def test_detect_blocked_page_flags_captcha_and_cloudflare():
    assert detect_blocked_page("Just a moment... Checking your browser", 403) == "bot_challenge"
    assert detect_blocked_page("Please verify you are human (reCAPTCHA)", 200) == "captcha"
    assert detect_blocked_page("APT29 Threat Advisory 2026", 200) is None
