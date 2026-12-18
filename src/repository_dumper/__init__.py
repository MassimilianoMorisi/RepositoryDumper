from importlib.metadata import PackageNotFoundError, version

from repository_dumper.config import DEFAULT_CONFIG_FILENAME, DumpConfig
from repository_dumper.core import (
    DEFAULT_ENCODING,
    DEFAULT_OUTPUT_FILENAME,
    DirectoryNode,
    DirectoryWalker,
    ExportWriter,
    IgnoreRuleMatcher,
    ProjectSourceExporter,
    TreeFormatter,
)

try:
    __version__ = version("repository-dumper")
except PackageNotFoundError:
    __version__ = "0.0.0.dev0"

__all__ = [
    "__version__",
    "DEFAULT_CONFIG_FILENAME",
    "DEFAULT_ENCODING",
    "DEFAULT_OUTPUT_FILENAME",
    "DirectoryNode",
    "DirectoryWalker",
    "DumpConfig",
    "ExportWriter",
    "IgnoreRuleMatcher",
    "ProjectSourceExporter",
    "TreeFormatter",
]