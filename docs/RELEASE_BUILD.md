# Building the complete edition

The 1.5 cross-platform candidates use `scripts/package_cross_platform_candidate.py`, independently verified private payloads, and the runtime pairs pinned in `app/phase13/compatibility_v3.py`. The macOS candidate is Intel-only, ad-hoc signed and not notarized. The service Dockerfile enables the approved v3 policy while continuing to accept v2 rooms; deployed v2 clients cannot join v3 rooms. The notes below describe the previous Windows build pipeline and v2 release.

The complete executable includes the modified game and artwork. The project owner reports holding distribution permission for the original and modified game and the team artwork; the documentation of that permission has not been independently authenticated. Do not assume that this statement grants third parties a broader license.

Builds require the exact Tecmo Bowl (USA) PRG0 original, held locally by the builder; no full original or modified ROM is committed here. The supplied edit plan checks all source bytes and the final SHA-256. Do not overwrite the original ROM.

1. Install Python 3.13 and the pinned packages in `packaging/requirements-phase13-lock.txt`, Windows x64 .NET SDK 8.0.428, and a UCRT64 MinGW toolchain with DirectXMath. Restore the MesenCE NuGet packages specified in its UI project.
2. Put the legally obtained canonical ROM at the project root as `Tecmo Bowl (USA).nes`. Run `python scripts/phase15_prepare_release.py --base "Tecmo Bowl (USA).nes"`. This prepares a checked game and the graphics pack under `builds/`.
3. Build the customized MesenCE binary and the separate controller-setup binary using the [MesenCE source instructions](PHASE15_MESENCE_SOURCE.md). Install their outputs at `builds/startup-artifact/mesen-native/Mesen.exe` and `builds/phase14/controller-setup-native/Mesen.exe`. Install the UCRT64 license files where `scripts/phase11_package.py` expects them, or adjust the paths to your local toolchain.
4. Run `python scripts/phase11_package.py --full-release --rights-confirmed --celebrations --service-endpoint wss://tecmo-private-rooms.onrender.com/ --revision <unique-revision> --emulator-executable builds/startup-artifact/mesen-native/Mesen.exe`. Confirm distribution permissions before using the rights flag. The output goes under `builds/release/`.
5. Test the executable with `--self-test --home <fresh-temp-directory> --result <result-json>` and compare its manifest against the intended release. The self-test is headless; it does not replace an actual graphical or physical-controller check.

The branding pack, modification plan and frontend images are provided for this authorized project; their presence does not grant unrelated use of third-party team marks. Generated ROMs and executable binaries do not belong in Git history. The online service uses protocol `tecmo-online-v2`; never weaken match identity checks to force compatibility.

## Source and licenses

MesenCE is GPLv3; the release includes a corresponding-source archive and license text. Its native core and both emulator executables were rebuilt byte-for-byte locally with the recorded toolchain and dependencies; see `PHASE15_MESENCE_SOURCE.md` for scope and remaining reproducibility limits. Third-party dependency notices and the NuGet metadata inventory are in `licenses/phase15/`; the Python app bundles the relevant notices. `DotNet.Bundle` 0.9.13 appears to be an MSBuild-only dependency and has no license declaration in its package metadata; it is not included in the Windows runtime assets, but its use and licensing should be independently reviewed for any redistributed build tooling.
