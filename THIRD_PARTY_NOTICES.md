# Third-party notices and scope

The MIT licence in `LICENSE` applies to the independently developed source code
in this repository, including the FUTO v4 bridge glue in
`tools/futo_v4_bridge/`.

This repository does **not** contain or redistribute:

- Apple source code or personal Apple keyboard data;
- FUTO Keyboard source code, binaries or signing keys;
- Gboard or HeliBoard source code;
- compiled dictionaries, archive contents or real vocabulary from an owner's
  device.

## FUTO Keyboard bridge

`tools/futo_v4_bridge/` is original MIT-licensed glue. It is compiled against an
operator-supplied checkout of FUTO Keyboard:

```text
https://github.com/futo-org/android-keyboard
```

FUTO Keyboard is licensed under the **FUTO Source First License 1.1-kb**.
FUTO source, headers, binaries and compiled objects remain outside this
repository. Anyone building or redistributing the bridge or a FUTO-derived APK
must independently comply with the FUTO licence, including its free,
non-commercial distribution, notice-preservation and modification-notice
requirements.

The hardened FUTO fork source is public at
<https://github.com/48222/android-keyboard> under the FUTO Source First License
1.1-kb. No public fork APK release is provided; any binary must be built and
signed by the operator under the same licence terms.

## Optional external tools

Some workflows can optionally invoke external tools such as AOSP `dicttool_aosp`
or `apksigner`. Those tools are not distributed here and remain subject to
their own licences.

## Development dependencies

Development-only dependencies declared in `pyproject.toml` (pytest, ruff and
build) are installed by the developer and remain subject to their respective
licences. Runtime code uses only the Python standard library.

## Trademarks

Apple, Gboard, HeliBoard and FUTO are trademarks of their respective owners.
This project is independent and is not affiliated with or endorsed by any of
them.
