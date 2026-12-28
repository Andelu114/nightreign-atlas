# Nightreign Atlas 3.8.2

Nightreign Atlas is an unofficial Windows companion for ELDEN RING NIGHTREIGN.
The Atlas source is distributed under the GNU Affero General Public License, version 3 only. See LICENSE.

## Upstream

[NeuraXmy / Nightreign Overlay Helper v1.1.2](https://github.com/NeuraXmy/nightreign-overlay-helper/tree/4a6bc6aaf8269e191ab80f67fadc02f78448b09c) provides the map detector, map data, recognition models, DAY templates and offline test samples. Upstream credits Fuwish for map extraction support. See the [upstream notices](https://github.com/NeuraXmy/nightreign-overlay-helper/blob/4a6bc6aaf8269e191ab80f67fadc02f78448b09c/src/nightreign_overlay/resources/licenses/THIRD-PARTY-NOTICES.md).

The setup script retrieves selected files from that pinned upstream source archive and saves the upstream license and README under src. Python and third-party packages are installed separately and retain their respective licenses.

## Atlas changes

Version 3.8.2 adds optional local PCM playback with Windows speech fallback. Voice recordings are not included.

Version 3.8 adds editable HUD layouts, event-based speech, treasure and event references based on the upstream dataset. Encounter suggestions reference [Nightreign DB](https://mmachida.github.io/nightreigndb/) and [Nightfarer Ledger](https://nightfarerledger.com/codex/bosses/centipede-demon). Approximate possible scarab locations refer to [神攻略](https://kamikouryaku.net/nightreign_eldenring/?%E3%82%B9%E3%82%AB%E3%83%A9%E3%83%99) and [The Fifth Matt](https://thefifthmatt.github.io/nightreign/). Actual spawns are random.

Version 3.7 adds local Chinese speech, expedition reset checks, an Evergaol label pass, and optional key detours. Additional approximate terrain encounters reference [Mountaintop](https://thefifthmatt.github.io/nightreign/caligo/262.html) and [Crater](https://thefifthmatt.github.io/nightreign/libra/187.html). Speech uses installed Windows voices.

The Atlas client adds a Windows capture loop, zoom registration, tactical display, player marker recognition, optional two-player route planning, controller wake-up, countdown overlay, optional level and rune recognition, fixed Noklateo encounters (approximate locations from [The Fifth Matt’s pattern map](https://thefifthmatt.github.io/nightreign/fulghor/235.html)), an adaptive next-level cost indicator and offline regression tests. The release layout places the client at the repository root. The precomputed route table duo.json can be regenerated with atlas_routes.py after setup.

Game names, artwork and trademarks belong to their respective owners. This project is not affiliated with or endorsed by FromSoftware or Bandai Namco.
