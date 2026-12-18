from pathlib import Path
from typing import Optional, Sequence
import argparse
import sys

from repository_dumper import __version__
from repository_dumper.config import DEFAULT_CONFIG_FILENAME, DumpConfig
from repository_dumper.core import DEFAULT_OUTPUT_FILENAME, ProjectSourceExporter


def build_parser() -> argparse.ArgumentParser:
    args_parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description=(
            "Recursively scans a project directory, extracts all source files, "
            "and writes them into a single text file with file paths as headers"
        ),
        add_help=True,
    )

    args_parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"repo-dump {__version__}",
        help="Show program's version number and exit",
    )

    args_parser.add_argument(
        "-r",
        "--root-dir",
        dest="root_dir",
        action="store",
        type=str,
        default=None,
        required=False,
        help="Root directory to scan (defaults to the current working directory '.')",
    )

    args_parser.add_argument(
        "-o",
        "--output-file",
        dest="output_file",
        action="store",
        type=str,
        default=None,
        required=False,
        help=f"Output file path (defaults to '<root_dir>/{DEFAULT_OUTPUT_FILENAME}')",
    )

    args_parser.add_argument(
        "-e",
        "--allowed-extensions",
        dest="allowed_extensions",
        action="store",
        type=str,
        nargs="+",
        default=None,
        required=False,
        help="Allowed file extensions without leading dots (e.g. py java; leading dots also accepted)",
    )

    args_parser.add_argument(
        "--exclude-extensions",
        dest="exclude_extensions",
        action="store",
        type=str,
        nargs="+",
        default=None,
        required=False,
        help="File extensions to exclude without leading dots (e.g. pyc md; leading dots also accepted)",
    )

    args_parser.add_argument(
        "--exclude-files",
        dest="exclude_files",
        action="store",
        type=str,
        nargs="+",
        default=None,
        required=False,
        help="Specific file names to exclude (e.g. secrets.json)",
    )

    args_parser.add_argument(
        "--exclude-folders",
        dest="exclude_folders",
        action="store",
        type=str,
        nargs="+",
        default=None,
        required=False,
        help="Specific folder names to exclude (e.g. .git, node_modules)",
    )

    args_parser.add_argument(
        "--exclude-from-files",
        dest="exclude_from_files",
        action="extend",
        type=str,
        nargs="+",
        default=None,
        required=False,
        help=(
            "One or more paths to .gitignore-style files specifying patterns to exclude, "
            "evaluated in order so later files override earlier ones "
            "(if any filename is '.gitignore', the '.git' directory is excluded automatically)"
        ),
    )

    args_parser.add_argument(
        "--list-only",
        dest="list_only",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "Print matched file paths to stdout without generating or modifying "
            "the output file"
        ),
    )

    args_parser.add_argument(
        "--tree",
        dest="tree",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "Display matched files and folders as a visual tree "
            "(sub-option of --list-only)"
        ),
    )

    args_parser.add_argument(
        "--config",
        dest="config_file",
        action="store",
        type=str,
        default=None,
        required=False,
        help=(
            "Path to a JSON configuration file "
            f"(auto-loads './{DEFAULT_CONFIG_FILENAME}' if present)"
        ),
    )

    args_parser.add_argument(
        "--no-config",
        dest="no_config",
        action="store_true",
        default=False,
        help=f"Ignore any auto-detected './{DEFAULT_CONFIG_FILENAME}' configuration file",
    )

    args_parser.add_argument(
        "--save-config",
        dest="save_config",
        action="store_true",
        default=False,
        help=(
            "Save the provided CLI options to the configuration file "
            f"(defaults to './{DEFAULT_CONFIG_FILENAME}') and exit without running"
        ),
    )

    return args_parser


def _apply_cli_overrides(base_config: DumpConfig, args: argparse.Namespace) -> DumpConfig:
    return base_config.with_overrides(
        root_dir=args.root_dir,
        output_file=args.output_file,
        allowed_extensions=args.allowed_extensions,
        exclude_extensions=args.exclude_extensions,
        exclude_files=args.exclude_files,
        exclude_folders=args.exclude_folders,
        exclude_from_files=args.exclude_from_files,
        list_only=args.list_only,
        tree=args.tree,
    )


def main(argv: Optional[Sequence[str]] = None) -> None:
    args_parser: argparse.ArgumentParser = build_parser()
    args: argparse.Namespace = args_parser.parse_args(argv)

    if args.config_file and args.no_config:
        args_parser.error("--config and --no-config cannot be used together")

    if args.save_config and args.no_config:
        args_parser.error("--save-config and --no-config cannot be used together")

    try:
        if args.save_config:
            config_to_save: DumpConfig = _apply_cli_overrides(DumpConfig(), args)
            if config_to_save.tree and not config_to_save.list_only:
                args_parser.error("--tree can only be used together with --list-only")

            target_path: Path = Path(args.config_file or DEFAULT_CONFIG_FILENAME)
            saved_path: Path = config_to_save.save(target_path)
            print(f"Configuration saved to {saved_path}")
            return

        base_config: DumpConfig
        if args.config_file is not None:
            base_config = DumpConfig.from_file(args.config_file)
        elif not args.no_config and Path(DEFAULT_CONFIG_FILENAME).exists():
            base_config = DumpConfig.from_file(DEFAULT_CONFIG_FILENAME)
        else:
            base_config = DumpConfig()

        effective_config: DumpConfig = _apply_cli_overrides(base_config, args)
        if effective_config.tree and not effective_config.list_only:
            args_parser.error("--tree can only be used together with --list-only")

        project_source_exporter: ProjectSourceExporter = ProjectSourceExporter(
            effective_config.root_dir, effective_config.output_file
        )

        if effective_config.list_only:
            listing: str = project_source_exporter.list_entries(
                allowed_extensions=effective_config.allowed_extensions,
                exclude_extensions=effective_config.exclude_extensions,
                exclude_files=effective_config.exclude_files,
                exclude_folders=effective_config.exclude_folders,
                exclude_from_files=effective_config.exclude_from_files,
                as_tree=effective_config.tree,
            )
            if listing:
                print(listing)
        else:
            project_source_exporter.run(
                allowed_extensions=effective_config.allowed_extensions,
                exclude_extensions=effective_config.exclude_extensions,
                exclude_files=effective_config.exclude_files,
                exclude_folders=effective_config.exclude_folders,
                exclude_from_files=effective_config.exclude_from_files,
            )
    except (FileNotFoundError, IsADirectoryError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)