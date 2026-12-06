# TiviMate EPG — US, European & Arabic channels

An automatically refreshed XMLTV programme guide generated from public EPG source data and a sanitized channel-name/EPG-ID list.

**Active TiviMate EPG URL:**  
https://github.com/atharui/tivimate-epg/releases/download/epg-current/guide.xml.gz

The guide is released via **GitHub Releases**, not GitHub Pages. GitHub Actions runs at about 06:17 and 18:17 Saudi time; actual start times may vary. No local PowerShell tasks, VPS, or IPTV credentials are required.

## Reliability and correctness

Additional source coverage includes the daily Arabic XMLTV feed from iiMNM/arabic-epg, country-specific EPG.PW feeds (DE, FR, GB, RU, US), and additional country files from IPTV-EPG.org. EPGShare channel display names are read from the XMLTV itself in addition to the text index. Existing identity matches have priority; new exact formatting and quality-suffix aliases are used for previously unmatched channels only, with schedule validation and source disagreements still checked. No source is assumed fresh before checking its programmes.

1. The Python builder gathers programme data from external sources and matches channels by ID, bilingual display-name and US affiliate callsign.
2. The schedule engine loads current listings for candidate feeds, compares title sequences and UTC offsets up to ±24 hours, identifies disagreements and checks alternate sources before publication. Explicit regional variants are not interchangeable; an exact named time-shift can be matched, while ambiguous regional versions are exposed separately for manual assignment. The evidence score measures agreement among guide sources, not live-stream identity. Sources from the same distributor are not counted as independent evidence. Missing or stale listings are excluded. A schedule starting within 24 hours remains eligible even if no programme is on at the exact build time. Strong existing identity matches are retained when guide publishers disagree, but flagged for review with separate manual alternatives; a known wrong feed is still blocked.
3. Known provider-ID mistakes are refused. If a single EPG ID points to **different source schedules**, all conflicting mappings are quarantined rather than arbitrarily selecting the first.
4. `epg_quality.py` checks the XMLTV data, removes duplicate events and invalid durations, and quarantines **contradictory titles occupying the same time slot**. Expired listings beyond the useful window are removed.
5. `publish_guide.py` validates the **sanitized** XMLTV, checks current/future listings, and calculates coverage from the programme records actually included.
6. The Release asset `guide.xml.gz` is updated only after all tests and quality gates pass. Follow the workflow status at [Actions](https://github.com/atharui/tivimate-epg/actions).

**Important limitations:** A validated XMLTV file still cannot prove a broadcast's real schedule matches the channel. Some source schedules may be wrong without containing invalid times or contradictory records. Channels with missing or incorrect playlist `tvg-id` may require using **Assign EPG** in TiviMate or corrections by the IPTV provider. Never invent programmes simply to raise the coverage percentage.

The release includes `EPG_Schedule_Evidence.json` with per-channel comparisons, UTC offset estimates, overlap and title agreement, and `EPG_Public_Review.csv` with the confidence and verdict. Scores are 90 (three distinct distributor families agreeing pairwise for at least 24 hours, >=90% agreement and >=10 aligned starts per pair), 80 (agreement across distributor families), 65 (same-family agreement), 45 (single/sparse source), 35 (conflict, existing strong identity retained; review required), 20 (conflict, not assigned), or 0 (not assigned). Offset estimates are not automatically applied. The last observed UK schedule for the single provider-labelled USA Comedy Central stream is provisionally restored under its original ID, using only UK sources; separate US and UK manual options remain available. The observed feed must be rechecked against the live broadcast. Country prefixes and place names no longer count as time-shift labels; incorrect provider IDs and NFL team feeds get exact-name/full-affiliate manual alternatives where available, not fabricated programmes. The exact playlist row USA: TV LAND HD is linked to Eastern under a stable EPG ID after the user confirmed the live broadcast on 1 December 2026. For this single confirmed Eastern stream, the published guide exposes only TV Land EASTERN as the first display-name, with the original playlist name as an alias; Pacific is not published unless another TV Land stream needs it. TiviMate may require one manual Eastern assignment because the provider omitted tvg-id.

The current global audit covers all 11,042 playlist rows (2,283 USA, 6,374 Europe, 2,385 Arabic). AMCCHANNELS1 and FANDUEL1 are added as supplemental US sources from the public EPGShare index; they are not counted as independent distributors. Contradictory explicit East/West/shift IDs are rejected; fuzzy name matches need cross-distributor corroboration before publication. The final review includes actual covered hours and longest gap over the next 72 hours for each playlist row, alongside regional totals. A 65-hour coverage threshold with no gap over two hours defines good schedule coverage, not proof of live-stream identity. Distributor agreement is not a guarantee of independent upstream data.

Each successful refresh also publishes `EPG_Published_Status.json` and `EPG_Coverage_Changes.csv`, comparing actual final programme coverage to the previous release. The public review counts are reconciled with the cleaned guide.

### Known provider-side mistakes

See [KNOWN_ID_ISSUES.md](KNOWN_ID_ISSUES.md). The publicly shared playlist metadata contained at least four clearly mismatched beIN channel IDs. These cannot be fixed for the live IPTV account merely by editing our XMLTV builder.

## Privacy

The public `channels.csv` contains channel names and guide identifiers but **no subscription passwords, stream addresses, IPTV server access URLs, or provider stream IDs**. Never upload TiviMate backups or raw account exports. External EPG providers may have distribution terms that need to be respected.

## Debugging

- [Latest guide asset](https://github.com/atharui/tivimate-epg/releases/download/epg-current/guide.xml.gz)
- [Workflow history and audit logs](https://github.com/atharui/tivimate-epg/actions)
- [Latest Release](https://github.com/atharui/tivimate-epg/releases/tag/epg-current)

If GitHub's workflow fails, investigate the test, source-download, quality-check, or release step before triggering another run. Do not clear your working TiviMate guide until a replacement has been verified.

