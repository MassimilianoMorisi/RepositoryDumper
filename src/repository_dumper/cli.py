from typing import Optional, Sequence
import argparse
import sys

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
        "-r",
        "--root-dir",
        dest="root_dir",
        action="store",
        type=str,
        default=".",
        required=False,
        help="Root directory to scan (defaults to the current working directory '.')",
    )

    args_parser.add_argument(
        "-o",
        "--output-file",
        dest="output_file",
        action="store",
        type=str,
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
        required=False,
        help="Allowed file extensions without leading dots (e.g. py java; leading dots also accepted)",
    )

    args_parser.add_argument(
        "--exclude-extensions",
        dest="exclude_extensions",
        action="store",
        type=str,
        nargs="+",
        required=False,
        help="File extensions to exclude without leading dots (e.g. pyc md; leading dots also accepted)",
    )

    args_parser.add_argument(
        "--exclude-files",
        dest="exclude_files",
        action="store",
        type=str,
        nargs="+",
        required=False,
        help="Specific file names to exclude (e.g. secrets.json)",
    )

    args_parser.add_argument(
        "--exclude-folders",
        dest="exclude_folders",
        action="store",
        type=str,
        nargs="+",
        required=False,
        help="Specific folder names to exclude (e.g. .git, node_modules)",
    )

    args_parser.add_argument(
        "--exclude-from-files",
        dest="exclude_from_files",
        action="extend",
        type=str,
        nargs="+",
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
        action="store_true",
        default=False,
        help=(
            "Print matched file paths to stdout without generating or modifying "
            "the output file"
        ),
    )

    args_parser.add_argument(
        "--tree",
        dest="tree",
        action="store_true",
        default=False,
        help=(
            "Display matched files and folders as a visual tree "
            "(sub-option of --list-only)"
        ),
    )

    return args_parser


def main(argv: Optional[Sequence[str]] = None) -> None:
    args_parser: argparse.ArgumentParser = build_parser()
    args: argparse.Namespace = args_parser.parse_args(argv)

    if args.tree and not args.list_only:
        args_parser.error("--tree can only be used together with --list-only")

    project_source_exporter: ProjectSourceExporter = ProjectSourceExporter(
        args.root_dir, args.output_file
    )

    try:
        if args.list_only:
            listing: str = project_source_exporter.list_entries(
                allowed_extensions=args.allowed_extensions,
                exclude_extensions=args.exclude_extensions,
                exclude_files=args.exclude_files,
                exclude_folders=args.exclude_folders,
                exclude_from_files=args.exclude_from_files,
                as_tree=args.tree,
            )
            if listing:
                print(listing)
        else:
            project_source_exporter.run(
                allowed_extensions=args.allowed_extensions,
                exclude_extensions=args.exclude_extensions,
                exclude_files=args.exclude_files,
                exclude_folders=args.exclude_folders,
                exclude_from_files=args.exclude_from_files,
            )
    except (FileNotFoundError, IsADirectoryError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)