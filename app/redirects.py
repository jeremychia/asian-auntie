from urllib.parse import urlparse


def same_site_path(url: str | None) -> str | None:
    """The url if it is a path on this site, else None, so a crafted link cannot send users elsewhere.

    Browsers read a backslash as a slash, so "/\\evil.com" would leave the site like "//evil.com".
    """
    if not url or not url.startswith("/") or "\\" in url or url.startswith("//"):
        return None
    if any(ord(character) < 32 for character in url):
        return None
    parsed = urlparse(url)
    return url if not parsed.scheme and not parsed.netloc else None
