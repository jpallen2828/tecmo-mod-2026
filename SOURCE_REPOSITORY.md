# Source-only repository

This private repository tracks the parent application, Phase 12 match preparation, Phase 13 networking, tests, deployment specification and MesenCE integration patch. The original game, ROM-derived data, restricted artwork, private builds and third-party executables are intentionally excluded. Building the private executable requires the separately held, authorized local inputs identified by the scripts and exact hashes. No private executable or game assets are deployed to Render.

MesenCE integration applies `patches/mesence/phase13-complete.patch` to MesenCE source commit `20ba206cef5ba207c21203176d02cb9f43dda9fb`; see `licenses/MesenCE-GPL-3.0.txt` and the upstream project for full corresponding source and notices. Python dependency versions are in `packaging/requirements-phase13-lock.txt`. The Python service's narrower dependency lock is `services/phase13/requirements.txt`.

For the private service deployment see `services/phase13/PHASE13_1_DEPLOY.md` and `render.yaml`. This source repository is not a release of game materials.
