---
name: cinema-manager
description: "Search configured movie sources for one high-quality Baidu, Xunlei, or BTIH magnet link, or recommend a movie by genre and verified IMDb rating before finding its resource. Use this skill whenever the user asks to find a movie resource, a movie download or magnet link, a 4K/BluRay/REMUX movie release, or says they do not know what movie to watch and wants a high-rated film by genre—even if they never mention Cinema Manager or a skill."
compatibility: "Requires Python 3.10+ and network access. Specific-title search needs no API key; recommendations require TMDB_API_KEY and OMDB_API_KEY. Runtime uses only the Python standard library."
---

# Cinema Manager

Use the bundled CLI to search real movie sources instead of inventing titles, ratings, or links. The tool is read-only: it does not log in to cloud drives, save shares, move files, or install dependencies.

## Choose the workflow

1. If the user names a movie, run `search`.
2. If the user asks what to watch by genre, rating, or popularity, run `recommend`.
3. If the user asks which sources are active, run `plugins`.
4. Treat `auto` as a compatibility alias for `search`; prefer `search` in new work.

Use actual movie titles in every search. Do not test movie-only sources with operating systems, software names, or other unrelated terms. The bundled torrent plugins restrict searches to movie categories where the source supports it.

## Search a specific movie

```bash
python3 "{baseDir}/scripts/cinema.py" search "电影名"
```

The command writes diagnostics to stderr and exactly one validated URL to stdout on success. Return that one URL to the user. Do not copy progress messages into the answer.

When `TMDB_API_KEY` is available, the CLI resolves a localized movie title to an IMDb ID and also queries Torrentio. Without that key, Torrentio is skipped and the other configured sources still run, so specific-title search remains keyless.

The selector collects candidates from every enabled plugin before ranking them. It favors quality tags in release titles, including 8K/4K/2160p, BluRay/REMUX, Dolby Vision/HDR, Atmos/TrueHD, HEVC/H.265, and subtitles. Title quality remains the primary rank; among equal title-quality scores, a parsed file size ranks larger releases first. It then tries candidates from highest rank to lowest and falls back when extraction or strict URL validation fails.

## Recommend a movie

Translate the user's request into explicit arguments:

```bash
python3 "{baseDir}/scripts/cinema.py" recommend \
  --genre "悬疑" \
  --min-rating 8 \
  --min-votes 10000
```

Use the user's numeric thresholds when provided. Otherwise keep the CLI defaults: IMDb rating `7.5` and IMDb votes `1000`.

The recommendation pipeline:

1. Resolves the official TMDb movie genre.
2. Uses TMDb Discover to obtain movie candidates.
3. Uses OMDb to verify IMDb rating and vote count.
4. Sorts qualifying movies by IMDb rating, then votes.
5. Tries localized title plus year, localized title, original title plus year, and original title.
6. Rejects a resource when its title does not contain the recommended movie's localized or original title.
7. Returns the first ranked movie with a validated, title-matched resource link.

On success stdout is one JSON object. Parse it and answer concisely with:

```text
推荐：<title> (<year>)
IMDb：<imdb_rating>（<imdb_votes> 票）
资源：<url>
```

Do not claim that TMDb supplies IMDb ratings. TMDb discovers candidates; OMDb supplies the IMDb fields used for filtering.

## Configuration

Without a private `config.json`, the CLI reads `{baseDir}/config.example.json`. The default configuration enables these remote sources:

- `wp365`
- `glodls`
- `rargb`
- `btbtla`
- `torrentio`

The optional `local_catalog` source is disabled by default. The `example.py` development template is not bundled.

Specific-title search does not require metadata keys. Recommendation requires:

```bash
export TMDB_API_KEY="TMDb API Key (v3 auth)"
export OMDB_API_KEY="OMDb API Key"
```

Environment variables override file values. Never print, log, include in URLs shown to the user, or save these values in outputs. If keys are missing, explain that they can be obtained from:

- TMDb: `https://www.themoviedb.org/settings/api`
- OMDb: `https://www.omdbapi.com/apikey.aspx`

Torrentio uses the anonymous `https://torrentio.strem.fun` Addon by default. A private `config.json` may set `plugins.torrentio.addon_url` to a provider/quality configuration generated at `https://torrentio.strem.fun/configure`. Do not configure, print, or persist Real-Debrid, AllDebrid, or similar API keys; streams without a valid 40-character hexadecimal `infoHash` are ignored.

Use TMDb's short **API Key (v3 auth)** with the current CLI, not the long API Read Access Token.

For persistent customization, copy the example next to the Skill and edit the ignored file:

```bash
cp "{baseDir}/config.example.json" "{baseDir}/config.json"
```

Run the interactive setup only when the user explicitly requests it:

```bash
python3 "{baseDir}/scripts/setup.py"
```

## Inspect active sources

```bash
python3 "{baseDir}/scripts/cinema.py" plugins
```

This command only loads plugin metadata; it does not search or download anything.

## Handle failures honestly

- If the command exits without a link, say that no currently configured source returned a valid resource. Do not fabricate or repair a URL manually.
- If a remote source fails, allow the built-in fallback to continue across remaining sources and candidates.
- If OMDb reports an invalid key or exhausted quota, ask the user to verify the key or quota without echoing upstream credentials.
- Keep specific-title search available when recommendation keys are absent.
- Do not install Python packages or browsers; the runtime is standard-library-only.

Only help users access content they are legally permitted to use. Do not log in to accounts, bypass access controls, or modify cloud-drive contents.
