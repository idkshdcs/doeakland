# Doeakland libraries

Doeakland 0.202 defines a local library directory format (format version 1). A library contains:

- `doeakland.library.json`: canonical manifest with product identity, library name/version, and a sorted file inventory.
- `files/`: source and resource files addressed by their relative POSIX paths.

Every file record contains its exact byte size and SHA-256 digest. Verification rejects missing or unmanifested files, path traversal, absolute paths, backslashes, case-insensitive collisions, symlinks, malformed records, oversized files, unknown manifest fields, and producer/version mismatches.

## Commands

Install the CLI from a checkout with Python 3.11+:

```sh
python -m pip install .
doeakland library create ./src ./dist/mylib.dlib --name mylib --version 1.0.0
doeakland library verify ./dist/mylib.dlib
```

Creation refuses to overwrite an existing destination and verifies the result before reporting success. Verification is offline and does not execute library code. A valid digest proves file integrity against the manifest, not that the code is trustworthy or safe.


## Cross-platform path and size limits

Library paths are normalized to Unicode NFC and validated against Windows device names, alternate data stream syntax, control characters, invalid/reserved filename characters, trailing dots/spaces, duplicate aliases, and file/directory collisions. This keeps a library created on one operating system from changing meaning when verified on another.

Each file is limited to 16 MiB, the complete library inventory is limited to 1 GiB, and the manifest is limited to 2 MiB. Verification enforces the aggregate limit from the manifest before reading payload files.
