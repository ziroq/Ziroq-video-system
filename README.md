# Ziroq Cinematic Engine

Free-first documentary production pipeline. The original `main` branch is preserved; this clean rebuild is on `rebuild/free-cinematic-engine`.

## First build
- Project JSON defines title, thumbnail promise, hook, narration and scene-specific visual briefs.
- Pillow creates original procedural science illustrations; FFmpeg adds motion and renders the video.
- Edge TTS creates narration; no paid generation API is required.
- A separate YouTube thumbnail is generated.
- GitHub Actions uploads the finished video and production report as an artifact.

## Run
GitHub → Actions → **Build Moon Documentary** → Run workflow. Download the `moon-documentary` artifact.

## Free tools and APIs
Required API keys: **none**. Runtime tools: Python, Pillow, Edge TTS, FFmpeg, GitHub Actions.
NASA Image and Video Library is an optional free research/asset-discovery API; check individual asset metadata and reuse notes before use. This first episode uses original procedural graphics and does not download NASA assets.
Pexels has a free API, but its official site currently reports new API key issuance is paused. It is not a dependency.
Gemini API advertises a free tier, but its developer terms require users to be 18+, so this build deliberately does not rely on it.
Edge TTS is an online speech service, not a guaranteed permanent SLA. If unavailable, the workflow will fail clearly; a later version can support a locally supplied voice track.
GitHub Actions free-minute limits and artifact retention depend on account settings.

## Editorial rules
- Title, thumbnail and first spoken line must make the same truthful promise.
- Use curiosity, stakes, escalating reveals and a payoff; never fabricate facts.
- Aim for varied 2–5 second shots; allow longer shots when narration needs clarity.
- No unrelated filler footage. Each scene has an explicit visual brief.
- Final image echoes the opening to encourage a natural replay.

## First episode
Title: **The Moon Is Moving Away From Earth — How Do We Know?**
Thumbnail: **3.8 CM / YEAR**
Hook: **The Moon is moving away from Earth. And we can measure it.**

Verify scientific claims and exact citations before publishing:
- https://science.nasa.gov/moon/
- https://science.nasa.gov/solar-system/moon/
