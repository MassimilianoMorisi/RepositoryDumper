"""
RepositoryDumper core engine
"""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Protocol, Sequence, Set, Tuple, Union
import os

from pathspec import GitIgnoreSpec

DEFAULT_ENCODING: str = "utf-8"
DEFAULT_OUTPUT_FILENAME: str = "repo_dump.txt"


class FileValidator(Protocol):

    def __call__(self, path: str) -> bool:
        ...


class DirValidator(Protocol):

    def __call__(self, path: str) -> bool:
        ...


@dataclass
class DirectoryNode:
    name: str
    path: str
    is_file: bool
    sub_items: Union[List["DirectoryNode"], None] = None


class NodeVisitor(Protocol):

    def __call__(self, node: DirectoryNode) -> None:
        ...


class IgnoreRuleMatcher:
    """Loads and evaluates .gitignore-style exclusion patterns."""

    def __init__(self, spec: GitIgnoreSpec, exclude_git_dir: bool = False) -> None:
        self.__spec: GitIgnoreSpec = spec
        self.__exclude_git_dir: bool = exclude_git_dir

    @classmethod
    def __read_ignore_lines(
        cls, ignore_file: Union[str, Path]
    ) -> Tuple[Path, List[str]]:
        ignore_path: Path = Path(ignore_file)

        if not ignore_path.exists():
            raise FileNotFoundError(f"Ignore file not found: '{ignore_path}'")

        if ignore_path.is_dir():
            raise IsADirectoryError(
                f"Ignore file path is a directory, expected a file: '{ignore_path}'"
            )

        try:
            raw_content: str = ignore_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"Ignore file '{ignore_path}' could not be decoded as UTF-8: {exc}"
            ) from exc
        except OSError as exc:
            raise OSError(f"Unable to read ignore file '{ignore_path}': {exc}") from exc

        return ignore_path, raw_content.splitlines()

    @classmethod
    def from_file(cls, ignore_file: Union[str, Path]) -> "IgnoreRuleMatcher":
        return cls.from_files([ignore_file])

    @classmethod
    def from_files(
        cls, ignore_files: Sequence[Union[str, Path]]
    ) -> "IgnoreRuleMatcher":
        """Load one or more ignore files in order (later files override earlier ones)."""
        if isinstance(ignore_files, (str, Path)):
            raise TypeError(
                "'ignore_files' must be a sequence of file paths, not a single path"
            )

        combined_lines: List[str] = []
        exclude_git_dir: bool = False

        for ignore_file in ignore_files:
            ignore_path: Path
            lines: List[str]
            ignore_path, lines = cls.__read_ignore_lines(ignore_file)
            combined_lines.extend(lines)
            if ignore_path.name == ".gitignore":
                exclude_git_dir = True

        spec: GitIgnoreSpec = GitIgnoreSpec.from_lines(combined_lines)
        return cls(spec=spec, exclude_git_dir=exclude_git_dir)

    def is_ignored(self, relative_posix_path: str, is_dir: bool = False) -> bool:
        if not relative_posix_path or relative_posix_path == ".":
            return False

        if is_dir:
            if self.__exclude_git_dir and Path(relative_posix_path).name == ".git":
                return True
            return self.__spec.match_file(f"{relative_posix_path}/")

        return self.__spec.match_file(relative_posix_path)


class DirectoryWalker:

    def __init__(
        self,
        root_dir: str,
        is_file_valid: Optional[FileValidator],
        is_dir_valid: Optional[DirValidator] = None,
    ) -> None:
        self.__root_dir: str = root_dir
        self.__root_node: Union[DirectoryNode, None] = None
        self.__is_file_valid: FileValidator = is_file_valid or (lambda path: True)
        self.__is_dir_valid: DirValidator = is_dir_valid or (lambda path: True)
        self.__node_visitor: NodeVisitor = lambda node: None

    @staticmethod
    def __resolve_node_name(path: str) -> str:
        return Path(path).name or path

    def __get_directory_tree_recursively(self, path: str) -> Union[DirectoryNode, None]:
        is_file: bool = os.path.isfile(path)

        if is_file:
            if self.__is_file_valid(path):
                return DirectoryNode(self.__resolve_node_name(path), path, is_file)

            return None

        if not self.__is_dir_valid(path):
            return None

        directory_name: str = self.__resolve_node_name(path)
        sub_items: List[DirectoryNode] = list()
        for entry in sorted(os.listdir(path)):
            entry_path: str = os.path.join(path, entry)
            item: Union[DirectoryNode, None] = self.__get_directory_tree_recursively(
                entry_path
            )
            if item:
                sub_items.append(item)

        return DirectoryNode(directory_name, path, False, sub_items)

    def __load_directory_tree(self) -> None:
        if not self.__root_node:
            self.__root_node = self.__get_directory_tree_recursively(self.__root_dir)

    @classmethod
    def __prune_empty_dirs(cls, node: DirectoryNode) -> Optional[DirectoryNode]:
        if node.is_file:
            return DirectoryNode(name=node.name, path=node.path, is_file=True)

        pruned_children: List[DirectoryNode] = []
        for child in (node.sub_items or []):
            pruned_child: Optional[DirectoryNode] = cls.__prune_empty_dirs(child)
            if pruned_child is not None:
                pruned_children.append(pruned_child)

        if not pruned_children:
            return None

        return DirectoryNode(
            name=node.name,
            path=node.path,
            is_file=False,
            sub_items=pruned_children,
        )

    def build_tree(self, prune_empty_dirs: bool = False) -> Optional[DirectoryNode]:
        self.__load_directory_tree()
        if self.__root_node is None:
            return None

        if prune_empty_dirs:
            return self.__prune_empty_dirs(self.__root_node)

        return self.__root_node

    def __walk_recursively(self, node: DirectoryNode) -> None:
        if node.is_file:
            self.__node_visitor(node)
            return

        for sub_node in (node.sub_items or []):
            self.__walk_recursively(sub_node)

        self.__node_visitor(node)

    def walk(self, visitor: NodeVisitor) -> None:
        self.__load_directory_tree()
        self.__node_visitor = visitor

        if self.__root_node:
            self.__walk_recursively(self.__root_node)


class TreeFormatter:
    """Formats a DirectoryNode tree as flat relative paths or a visual tree."""

    _BRANCH: str = "├── "
    _LAST_BRANCH: str = "└── "
    _VERTICAL: str = "│   "
    _EMPTY: str = "    "

    @classmethod
    def __format_dir_label(cls, name: str) -> str:
        if name == "/":
            return "/"
        return f"{name.rstrip('/')}/"

    @classmethod
    def collect_relative_paths(
        cls, root_node: Optional[DirectoryNode], root_dir: str
    ) -> List[str]:
        if root_node is None:
            return []

        paths: List[str] = []

        def visit(node: DirectoryNode) -> None:
            if node.is_file:
                rel_path: str = os.path.relpath(node.path, root_dir)
                paths.append(Path(rel_path).as_posix())
                return

            for child in (node.sub_items or []):
                visit(child)

        visit(root_node)
        return paths

    @classmethod
    def format_flat(
        cls, root_node: Optional[DirectoryNode], root_dir: str
    ) -> str:
        return "\n".join(cls.collect_relative_paths(root_node, root_dir))

    @classmethod
    def format_tree(cls, root_node: Optional[DirectoryNode]) -> str:
        if root_node is None:
            return ""

        if root_node.is_file:
            return root_node.name

        lines: List[str] = [cls.__format_dir_label(root_node.name)]

        def render_children(children: Sequence[DirectoryNode], prefix: str) -> None:
            total: int = len(children)
            for index, child in enumerate(children):
                is_last: bool = index == total - 1
                connector: str = cls._LAST_BRANCH if is_last else cls._BRANCH
                label: str = (
                    child.name if child.is_file else cls.__format_dir_label(child.name)
                )
                lines.append(f"{prefix}{connector}{label}")

                if not child.is_file and child.sub_items:
                    next_prefix: str = prefix + (
                        cls._EMPTY if is_last else cls._VERTICAL
                    )
                    render_children(child.sub_items, next_prefix)

        render_children(root_node.sub_items or [], "")
        return "\n".join(lines)


class ExportWriter:
    _OUTER_BORDER: str = "-" * 80
    _INNER_BORDER: str = "=" * 50

    @classmethod
    def __extract_path_from_root(cls, root_dir_name: str, absolute_path: str) -> str:
        path: Path = Path(absolute_path)

        try:
            start_index: int = path.parts.index(root_dir_name)
        except ValueError:
            return absolute_path

        path_segments: Sequence[str] = path.parts[start_index:]
        relative_path: Path = Path(*path_segments)

        return relative_path.as_posix()

    @classmethod
    def __get_formatted_block(cls, root_dir_name: str, filepath: str) -> Union[str, None]:
        if not os.path.isfile(filepath):
            return None

        try:
            content: str = Path(filepath).read_text(encoding=DEFAULT_ENCODING)
        except Exception:
            return None

        return (
            f"{cls._OUTER_BORDER}\n"
            f"\n"
            f"{cls._INNER_BORDER}\n"
            f"{cls.__extract_path_from_root(root_dir_name, filepath)}\n"
            f"{cls._INNER_BORDER}\n"
            f"\n"
            f"{content}\n"
            f"{cls._OUTER_BORDER}\n"
        )

    @classmethod
    def append_formatted_data_to_file(
        cls, output_file: str, root_dir_name: str, filepath: str
    ) -> None:
        formatted_content: Union[str, None] = cls.__get_formatted_block(
            root_dir_name, filepath
        )
        if not formatted_content:
            return

        with open(output_file, "at", encoding=DEFAULT_ENCODING) as file:
            file.write(formatted_content)


class ProjectSourceExporter:

    def __init__(self, root_dir: str, output_file: Optional[str] = None) -> None:
        self.__root_dir: str = root_dir
        self.__output_file: str = output_file or os.path.join(
            root_dir, DEFAULT_OUTPUT_FILENAME
        )
        self.__resolved_output_file: Path = Path(self.__output_file).resolve()
        self.__allowed_extensions: Optional[Set[str]] = None
        self.__exclude_extensions: Optional[Set[str]] = None
        self.__exclude_files: Union[List[str], None] = None
        self.__exclude_folders: Union[List[str], None] = None
        self.__ignore_matcher: Optional[IgnoreRuleMatcher] = None

    @staticmethod
    def __normalize_extensions(extensions: Optional[Sequence[str]]) -> Optional[Set[str]]:
        if not extensions:
            return None

        normalized: Set[str] = set()
        for ext in extensions:
            cleaned: str = ext.strip().lstrip(".").lower()
            if cleaned:
                normalized.add(f".{cleaned}")

        return normalized

    @staticmethod
    def __matches_extension(path: str, normalized_extensions: Set[str]) -> bool:
        suffixes: List[str] = [suffix.lower() for suffix in Path(path).suffixes]
        if not suffixes:
            return False

        for index in range(len(suffixes)):
            if "".join(suffixes[index:]) in normalized_extensions:
                return True

        return False

    def __to_relative_posix_path(self, path: str) -> str:
        rel_path: str = os.path.relpath(path, self.__root_dir)
        return Path(rel_path).as_posix()

    def __is_output_file(self, path: str) -> bool:
        try:
            return os.path.samefile(path, self.__output_file)
        except OSError:
            return Path(path).resolve() == self.__resolved_output_file

    def __is_dir_valid(self, path: str) -> bool:
        if path == self.__root_dir:
            return True

        if self.__exclude_folders and os.path.basename(path) in self.__exclude_folders:
            return False

        if self.__ignore_matcher:
            rel_path: str = self.__to_relative_posix_path(path)
            if self.__ignore_matcher.is_ignored(rel_path, is_dir=True):
                return False

        return True

    def __is_file_valid(self, path: str) -> bool:
        if self.__is_output_file(path):
            return False

        file_name: str = os.path.basename(path)

        if self.__exclude_files and file_name in self.__exclude_files:
            return False

        if self.__exclude_extensions and self.__matches_extension(
            path, self.__exclude_extensions
        ):
            return False

        if self.__ignore_matcher:
            rel_path: str = self.__to_relative_posix_path(path)
            if self.__ignore_matcher.is_ignored(rel_path, is_dir=False):
                return False

        if self.__allowed_extensions is None:
            return True

        return self.__matches_extension(path, self.__allowed_extensions)

    def __configure_filters(
        self,
        allowed_extensions: Optional[Sequence[str]] = None,
        exclude_extensions: Optional[Sequence[str]] = None,
        exclude_files: Optional[List[str]] = None,
        exclude_folders: Optional[List[str]] = None,
        exclude_from_files: Optional[Sequence[Union[str, Path]]] = None,
    ) -> None:
        if exclude_from_files is not None and isinstance(exclude_from_files, (str, Path)):
            raise TypeError(
                "'exclude_from_files' must be a sequence of paths, not a single path"
            )

        self.__allowed_extensions = self.__normalize_extensions(allowed_extensions)
        self.__exclude_extensions = self.__normalize_extensions(exclude_extensions)
        self.__exclude_files = exclude_files
        self.__exclude_folders = exclude_folders
        self.__ignore_matcher = (
            IgnoreRuleMatcher.from_files(exclude_from_files)
            if exclude_from_files
            else None
        )

    def __handle_node(self, node: DirectoryNode) -> None:
        if node.is_file:
            ExportWriter.append_formatted_data_to_file(
                self.__output_file, self.__root_dir, node.path
            )

    def collect_tree(
        self,
        allowed_extensions: Optional[Sequence[str]] = None,
        exclude_extensions: Optional[Sequence[str]] = None,
        exclude_files: Optional[List[str]] = None,
        exclude_folders: Optional[List[str]] = None,
        exclude_from_files: Optional[Sequence[Union[str, Path]]] = None,
    ) -> Optional[DirectoryNode]:
        """Scan the root directory without writing output and return the pruned matched tree."""
        self.__configure_filters(
            allowed_extensions=allowed_extensions,
            exclude_extensions=exclude_extensions,
            exclude_files=exclude_files,
            exclude_folders=exclude_folders,
            exclude_from_files=exclude_from_files,
        )

        directory_walker: DirectoryWalker = DirectoryWalker(
            self.__root_dir, self.__is_file_valid, self.__is_dir_valid
        )
        return directory_walker.build_tree(prune_empty_dirs=True)

    def list_entries(
        self,
        allowed_extensions: Optional[Sequence[str]] = None,
        exclude_extensions: Optional[Sequence[str]] = None,
        exclude_files: Optional[List[str]] = None,
        exclude_folders: Optional[List[str]] = None,
        exclude_from_files: Optional[Sequence[Union[str, Path]]] = None,
        as_tree: bool = False,
    ) -> str:
        """Return matched paths as newline-separated relative paths or a visual tree."""
        matched_tree: Optional[DirectoryNode] = self.collect_tree(
            allowed_extensions=allowed_extensions,
            exclude_extensions=exclude_extensions,
            exclude_files=exclude_files,
            exclude_folders=exclude_folders,
            exclude_from_files=exclude_from_files,
        )

        if as_tree:
            return TreeFormatter.format_tree(matched_tree)

        return TreeFormatter.format_flat(matched_tree, self.__root_dir)

    def run(
        self,
        allowed_extensions: Optional[Sequence[str]] = None,
        exclude_extensions: Optional[Sequence[str]] = None,
        exclude_files: Optional[List[str]] = None,
        exclude_folders: Optional[List[str]] = None,
        exclude_from_files: Optional[Sequence[Union[str, Path]]] = None,
    ) -> None:
        """Scan the root directory and write matching files to the output file.

        `allowed_extensions` and `exclude_extensions` are case-insensitive and
        accept dotless values (e.g., `["py", "java"]`) as well as dot-prefixed
        values (e.g., `[".py", ".java"]`) and compound extensions (e.g., `"d.ts"`).

        `exclude_from_files` accepts one or more .gitignore-style files evaluated
        in order so later files override earlier ones.
        """
        self.__configure_filters(
            allowed_extensions=allowed_extensions,
            exclude_extensions=exclude_extensions,
            exclude_files=exclude_files,
            exclude_folders=exclude_folders,
            exclude_from_files=exclude_from_files,
        )

        open(self.__output_file, "w", encoding=DEFAULT_ENCODING).close()
        self.__resolved_output_file = Path(self.__output_file).resolve()

        directory_walker: DirectoryWalker = DirectoryWalker(
            self.__root_dir, self.__is_file_valid, self.__is_dir_valid
        )
        directory_walker.walk(self.__handle_node)