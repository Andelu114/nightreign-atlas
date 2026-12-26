# Nightreign Atlas 3.5

Nightreign Atlas is an unofficial Windows companion for ELDEN RING NIGHTREIGN.
The Atlas source is distributed under the GNU Affero General Public License, version 3 only. See LICENSE.

## Upstream

[NeuraXmy / Nightreign Overlay Helper v1.1.2](https://github.com/NeuraXmy/nightreign-overlay-helper/tree/4a6bc6aaf8269e191ab80f67fadc02f78448b09c) provides the map detector, map data, recognition models, DAY templates and offline test samples. Upstream credits Fuwish for map extraction support. See the [upstream notices](https://github.com/NeuraXmy/nightreign-overlay-helper/blob/4a6bc6aaf8269e191ab80f67fadc02f78448b09c/src/nightreign_overlay/resources/licenses/THIRD-PARTY-NOTICES.md).

The setup script retrieves selected files from that pinned upstream source archive and saves the upstream license and README under src. Python and third-party packages are installed separately and retain their respective licenses.

## Atlas changes

The Atlas client adds a Windows capture loop, zoom registration, tactical display, player marker recognition, optional two-player route planning, controller wake-up, countdown overlay, optional level and rune recognition, a next-level cost indicator and offline regression tests. The release layout places the client at the repository root. The precomputed route table duo.json can be regenerated with atlas_routes.py after setup.

Game names, artwork and trademarks belong to their respective owners. This project is not affiliated with or endorsed by FromSoftware or Bandai Namco.
