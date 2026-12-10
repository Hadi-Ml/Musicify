"""Documented stubs for sources that cannot run server-side yet.

These exist so the provider chain stays honest: misconfiguration produces a
precise, logged reason instead of a mysterious "no lyrics found".

* ``betterlyrics`` — Better Lyrics' richsync sources (bLyrics, Portato,
  Legato, BiniLyrics) are served by one aggregate that mints its auth token
  behind a Cloudflare Turnstile captcha. Automating that is a captcha bypass,
  which we will not do. A user-supplied token is the only viable path.
* ``lyricsplus`` — the well-known base URL ``lyricsplus.prjktla.com`` no
  longer resolves. The endpoint used by your desktop plugin must be supplied
  before an adapter can be written.
"""

from __future__ import annotations

from .base import LyricsProvider as LyricsProviderProtocol, LyricsQuery, ProviderUnavailable


class _UnavailableProvider:
    id = "unavailable"
    label = "Unavailable"
    reason = "provider is not configured"

    def fetch(self, query: LyricsQuery):
        raise ProviderUnavailable(self.reason, provider=self.id)


class BetterLyricsProvider(_UnavailableProvider):
    id = "betterlyrics"
    label = "Better Lyrics"
    reason = (
        "Better Lyrics' lyric sources sit behind a Cloudflare Turnstile captcha; "
        "a server cannot obtain a token. Provide a user token to enable it."
    )


class LyricsPlusProvider(_UnavailableProvider):
    id = "lyricsplus"
    label = "LyricsPlus"
    reason = (
        "No working LyricsPlus endpoint is known (lyricsplus.prjktla.com no longer "
        "resolves). Set LYRICS_PLUS_BASE_URL and implement the adapter."
    )


betterlyrics_provider: LyricsProviderProtocol = BetterLyricsProvider()
lyricsplus_provider: LyricsProviderProtocol = LyricsPlusProvider()
