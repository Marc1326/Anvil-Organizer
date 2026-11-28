"""Native Ghost Recon Breakpoint ``.forge`` and ``.data`` primitives.

The module never loads the game's Windows Oodle DLL.  It validates raw or
natively decoded ``.data`` containers, can rebuild their algorithm-3 payload
blocks through a caller-supplied Linux codec, and stages Forge outputs without
committing them into a game installation.
"""

from __future__ import annotations

from anvil.core._grb_forge.common import (  # noqa: F401
    FORGE_MAGIC,
    FORGE_VERSION,
    CFD_MAGIC,
    MAX_READER_FILESET_ENTRIES,
    MAX_WRITER_FILESET_ENTRIES,
    MAX_FILESETS,
    MAX_TOTAL_ENTRIES,
    MAX_TABLE_BYTES,
    MAX_DATA_CONTAINER_BYTES,
    MAX_FORGE_BYTES,
    MAX_METADATA_BYTES,
    MAX_CFD_COMPRESSED_BLOCK,
    MAX_READ_PAYLOAD_BYTES,
    MAX_REBUILD_PAYLOAD_BYTES,
    OFFSET_RECORD_SIZE,
    INFO_RECORD_SIZE,
    SIDECAR_IDS,
    DataContainerError,
    ForgeFormatError,
    ForgePublishedError,
    _read_data_exact,
    _read_exact,
    _unpack,
    _require_range,
)
from anvil.core._grb_forge.fs import (  # noqa: F401
    _open_regular_readonly,
    _stable_stat,
    _publish_unnamed_file,
    _open_or_create_directory_nofollow,
    _dir_entry_has_inode,
    _path_has_directory_inode,
    _path_has_inode,
    _copy_exact,
)
from anvil.core._grb_forge.data import (  # noqa: F401
    DataManifest,
    _CompressedFileData,
    DataContainer,
)
from anvil.core._grb_forge.archive import (  # noqa: F401
    ForgeEntry,
    ForgeFileSet,
    ForgeImport,
    ForgeArchive,
)
from anvil.core._grb_forge.append import (  # noqa: F401
    _PreparedImport,
    _OutputEntry,
    _prepare_append_inputs,
    append_repoint,
    _updated_info_record,
    _xxhash64,
)
