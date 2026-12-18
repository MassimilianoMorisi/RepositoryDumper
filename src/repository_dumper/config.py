"""
RepositoryDumper configuration loader and serializer
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Union
import json

from repository_dumper.core import DEFAULT_ENCODING

DEFAULT_CONFIG_FILENAME: str = ".repo-dump.json"

_VALID_CONFIG_KEYS: FrozenSet[str] = frozenset(
    {
        "root_dir",
        "output_file",
        "allowed_extensions",
        "exclude_extensions",
        "exclude_files",
        "exclude_folders",
        "exclude_from_files",
        "list_only",
        "tree",
    }
)


@dataclass
class DumpConfig:
    """Persistent configuration options for RepositoryDumper."""

    root_dir: str = "."
    output_file: Optional[str] = None
    allowed_extensions: Optional[List[str]] = None
    exclude_extensions: Optional[List[str]] = None
    exclude_files: Optional[List[str]] = None
    exclude_folders: Optional[List[str]] = None
    exclude_from_files: Optional[List[str]] = None
    list_only: bool = False
    tree: bool = False

    @staticmethod
    def __validate_optional_non_empty_str(
        data: Dict[str, Any], key: str
    ) -> Optional[str]:
        value: Any = data.get(key)
        if value is None:
            return None

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"Config option '{key}' must be a non-empty string or null"
            )

        return value

    @staticmethod
    def __validate_optional_str_list(
        data: Dict[str, Any], key: str
    ) -> Optional[List[str]]:
        value: Any = data.get(key)
        if value is None:
            return None

        if not isinstance(value, list) or not all(
            isinstance(item, str) for item in value
        ):
            raise ValueError(
                f"Config option '{key}' must be a list of strings or null"
            )

        return list(value)

    @staticmethod
    def __validate_bool(data: Dict[str, Any], key: str, default: bool = False) -> bool:
        if key not in data or data[key] is None:
            return default

        value: Any = data[key]
        if not isinstance(value, bool):
            raise ValueError(f"Config option '{key}' must be a boolean")

        return value

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DumpConfig":
        if not isinstance(data, dict):
            raise ValueError("Configuration root must be a JSON object")

        unknown_keys: List[str] = sorted(
            key for key in data.keys() if key not in _VALID_CONFIG_KEYS
        )
        if unknown_keys:
            formatted_keys: str = ", ".join(f"'{key}'" for key in unknown_keys)
            raise ValueError(f"Unknown configuration key(s): {formatted_keys}")

        raw_root_dir: Optional[str] = cls.__validate_optional_non_empty_str(
            data, "root_dir"
        )
        root_dir: str = raw_root_dir if raw_root_dir is not None else "."
        output_file: Optional[str] = cls.__validate_optional_non_empty_str(
            data, "output_file"
        )
        allowed_extensions: Optional[List[str]] = cls.__validate_optional_str_list(
            data, "allowed_extensions"
        )
        exclude_extensions: Optional[List[str]] = cls.__validate_optional_str_list(
            data, "exclude_extensions"
        )
        exclude_files: Optional[List[str]] = cls.__validate_optional_str_list(
            data, "exclude_files"
        )
        exclude_folders: Optional[List[str]] = cls.__validate_optional_str_list(
            data, "exclude_folders"
        )
        exclude_from_files: Optional[List[str]] = cls.__validate_optional_str_list(
            data, "exclude_from_files"
        )
        list_only: bool = cls.__validate_bool(data, "list_only", default=False)
        tree: bool = cls.__validate_bool(data, "tree", default=False)

        if tree and not list_only:
            raise ValueError(
                "Config option 'tree' cannot be true when 'list_only' is false"
            )

        return cls(
            root_dir=root_dir,
            output_file=output_file,
            allowed_extensions=allowed_extensions,
            exclude_extensions=exclude_extensions,
            exclude_files=exclude_files,
            exclude_folders=exclude_folders,
            exclude_from_files=exclude_from_files,
            list_only=list_only,
            tree=tree,
        )

    @classmethod
    def from_file(cls, config_file: Union[str, Path]) -> "DumpConfig":
        config_path: Path = Path(config_file)

        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found: '{config_path}'")

        if config_path.is_dir():
            raise IsADirectoryError(
                f"Config file path is a directory, expected a file: '{config_path}'"
            )

        try:
            raw_content: str = config_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"Config file '{config_path}' could not be decoded as UTF-8: {exc}"
            ) from exc
        except OSError as exc:
            raise OSError(
                f"Unable to read config file '{config_path}': {exc}"
            ) from exc

        try:
            parsed_data: Any = json.loads(raw_content)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Invalid JSON in config file '{config_path}': {exc}"
            ) from exc

        try:
            return cls.from_dict(parsed_data)
        except ValueError as exc:
            raise ValueError(f"Invalid config file '{config_path}': {exc}") from exc

    def to_dict(self) -> Dict[str, Any]:
        if self.tree and not self.list_only:
            raise ValueError(
                "Config option 'tree' cannot be true when 'list_only' is false"
            )

        data: Dict[str, Any] = {"root_dir": self.root_dir}

        if self.output_file is not None:
            data["output_file"] = self.output_file
        if self.allowed_extensions is not None:
            data["allowed_extensions"] = list(self.allowed_extensions)
        if self.exclude_extensions is not None:
            data["exclude_extensions"] = list(self.exclude_extensions)
        if self.exclude_files is not None:
            data["exclude_files"] = list(self.exclude_files)
        if self.exclude_folders is not None:
            data["exclude_folders"] = list(self.exclude_folders)
        if self.exclude_from_files is not None:
            data["exclude_from_files"] = list(self.exclude_from_files)
        if self.list_only:
            data["list_only"] = True
        if self.tree:
            data["tree"] = True

        return data

    def save(self, config_file: Union[str, Path] = DEFAULT_CONFIG_FILENAME) -> Path:
        config_path: Path = Path(config_file)

        if config_path.exists() and config_path.is_dir():
            raise IsADirectoryError(
                f"Config file path is a directory, expected a file: '{config_path}'"
            )

        serialized: str = json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"

        try:
            if config_path.parent and not config_path.parent.exists():
                config_path.parent.mkdir(parents=True, exist_ok=True)
            config_path.write_text(serialized, encoding=DEFAULT_ENCODING)
        except OSError as exc:
            raise OSError(
                f"Unable to write config file '{config_path}': {exc}"
            ) from exc

        return config_path

    def with_overrides(
        self,
        *,
        root_dir: Optional[str] = None,
        output_file: Optional[str] = None,
        allowed_extensions: Optional[Sequence[str]] = None,
        exclude_extensions: Optional[Sequence[str]] = None,
        exclude_files: Optional[Sequence[str]] = None,
        exclude_folders: Optional[Sequence[str]] = None,
        exclude_from_files: Optional[Sequence[str]] = None,
        list_only: Optional[bool] = None,
        tree: Optional[bool] = None,
    ) -> "DumpConfig":
        effective_list_only: bool = (
            self.list_only if list_only is None else list_only
        )

        effective_tree: bool
        if tree is not None:
            effective_tree = tree
        elif list_only is False:
            effective_tree = False
        else:
            effective_tree = self.tree

        def resolve_list(
            current: Optional[List[str]], override: Optional[Sequence[str]]
        ) -> Optional[List[str]]:
            if override is not None:
                return list(override)
            if current is not None:
                return list(current)
            return None

        return DumpConfig(
            root_dir=self.root_dir if root_dir is None else root_dir,
            output_file=self.output_file if output_file is None else output_file,
            allowed_extensions=resolve_list(
                self.allowed_extensions, allowed_extensions
            ),
            exclude_extensions=resolve_list(
                self.exclude_extensions, exclude_extensions
            ),
            exclude_files=resolve_list(self.exclude_files, exclude_files),
            exclude_folders=resolve_list(self.exclude_folders, exclude_folders),
            exclude_from_files=resolve_list(
                self.exclude_from_files, exclude_from_files
            ),
            list_only=effective_list_only,
            tree=effective_tree,
        )