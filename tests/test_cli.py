from pathlib import Path
import json

import pytest

from repository_dumper import (
    DEFAULT_CONFIG_FILENAME,
    DEFAULT_OUTPUT_FILENAME,
    __version__,
)
from repository_dumper.cli import build_parser, main


@pytest.fixture(autouse=True)
def _isolate_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


def test_parse_long_flags() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "--root-dir",
            ".",
            "--output-file",
            "out.txt",
            "--allowed-extensions",
            "py",
            "md",
            "--exclude-extensions",
            "pyc",
            "--exclude-files",
            "secrets.json",
            "--exclude-folders",
            ".git",
            "node_modules",
            "--exclude-from-files",
            ".gitignore",
            ".dumpignore",
            "--list-only",
            "--tree",
            "--config",
            "custom.json",
            "--save-config",
        ]
    )

    assert args.root_dir == "."
    assert args.output_file == "out.txt"
    assert args.allowed_extensions == ["py", "md"]
    assert args.exclude_extensions == ["pyc"]
    assert args.exclude_files == ["secrets.json"]
    assert args.exclude_folders == [".git", "node_modules"]
    assert args.exclude_from_files == [".gitignore", ".dumpignore"]
    assert args.list_only is True
    assert args.tree is True
    assert args.config_file == "custom.json"
    assert args.no_config is False
    assert args.save_config is True


def test_parse_repeated_exclude_from_files_extends_list() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "--exclude-from-files",
            ".gitignore",
            "--exclude-from-files",
            ".dumpignore",
            ".localignore",
        ]
    )

    assert args.exclude_from_files == [".gitignore", ".dumpignore", ".localignore"]


def test_parse_short_flags_and_defaults() -> None:
    parser = build_parser()
    args = parser.parse_args(["-r", "src", "-o", "dump.txt", "-e", "py", "ts"])

    assert args.root_dir == "src"
    assert args.output_file == "dump.txt"
    assert args.allowed_extensions == ["py", "ts"]
    assert args.exclude_extensions is None
    assert args.exclude_files is None
    assert args.exclude_folders is None
    assert args.exclude_from_files is None
    assert args.list_only is None
    assert args.tree is None
    assert args.config_file is None
    assert args.no_config is False
    assert args.save_config is False


def test_parse_defaults_when_no_args_provided() -> None:
    parser = build_parser()
    args = parser.parse_args([])

    assert args.root_dir is None
    assert args.output_file is None
    assert args.allowed_extensions is None
    assert args.exclude_extensions is None
    assert args.exclude_files is None
    assert args.exclude_folders is None
    assert args.exclude_from_files is None
    assert args.list_only is None
    assert args.tree is None
    assert args.config_file is None
    assert args.no_config is False
    assert args.save_config is False


def test_main_defaults_to_current_working_directory(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("print('cwd')\n", encoding="utf-8")

    main([])

    output_file = tmp_path / DEFAULT_OUTPUT_FILENAME
    assert output_file.exists()
    result = output_file.read_text(encoding="utf-8")
    assert "print('cwd')" in result
    assert DEFAULT_OUTPUT_FILENAME not in result


def test_main_runs_with_all_flags(tmp_path: Path) -> None:
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "keep.py").write_text("print('ok')\n", encoding="utf-8")
    (repo_dir / "skip.md").write_text("# skip\n", encoding="utf-8")
    (repo_dir / "secret.py").write_text("SECRET = 1\n", encoding="utf-8")
    (repo_dir / "ignored_by_rule.py").write_text("RULE_IGNORED = 1\n", encoding="utf-8")

    ignored_dir = repo_dir / "ignored_dir"
    ignored_dir.mkdir()
    (ignored_dir / "nested.py").write_text("print('no')\n", encoding="utf-8")

    ignore_file = tmp_path / ".dumpignore"
    ignore_file.write_text("ignored_by_rule.py\n", encoding="utf-8")

    output_file = tmp_path / "snapshot.txt"

    main(
        [
            "--root-dir",
            str(repo_dir),
            "--output-file",
            str(output_file),
            "--allowed-extensions",
            "py",
            "md",
            "--exclude-extensions",
            "md",
            "--exclude-files",
            "secret.py",
            "--exclude-folders",
            "ignored_dir",
            "--exclude-from-files",
            str(ignore_file),
        ]
    )

    result = output_file.read_text(encoding="utf-8")
    assert "print('ok')" in result
    assert "# skip" not in result
    assert "SECRET = 1" not in result
    assert "RULE_IGNORED = 1" not in result
    assert "print('no')" not in result


def test_main_exclude_from_multiple_files_precedence(tmp_path: Path) -> None:
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / "keep.log").write_text("KEEP_LOG\n", encoding="utf-8")
    (repo_dir / "drop.log").write_text("DROP_LOG\n", encoding="utf-8")
    (repo_dir / "extra.tmp").write_text("DROP_TMP\n", encoding="utf-8")

    ignore_base = tmp_path / ".gitignore"
    ignore_base.write_text("*.log\n", encoding="utf-8")

    ignore_override = tmp_path / ".dumpignore"
    ignore_override.write_text("!keep.log\n*.tmp\n", encoding="utf-8")

    output_file = tmp_path / "snapshot.txt"

    main(
        [
            "-r",
            str(repo_dir),
            "-o",
            str(output_file),
            "--exclude-from-files",
            str(ignore_base),
            str(ignore_override),
        ]
    )

    result = output_file.read_text(encoding="utf-8")
    assert "KEEP_LOG" in result
    assert "DROP_LOG" not in result
    assert "DROP_TMP" not in result


def test_main_list_only_flat_and_tree_modes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo_dir = tmp_path / "demo_repo"
    repo_dir.mkdir()
    (repo_dir / "main.py").write_text("x = 1\n", encoding="utf-8")
    (repo_dir / "notes.md").write_text("# skip\n", encoding="utf-8")

    pkg_dir = repo_dir / "pkg"
    pkg_dir.mkdir()
    (pkg_dir / "core.py").write_text("y = 2\n", encoding="utf-8")

    skipped_dir = repo_dir / "docs"
    skipped_dir.mkdir()
    (skipped_dir / "guide.md").write_text("# guide\n", encoding="utf-8")

    output_file = tmp_path / "should_not_be_created.txt"

    main(
        [
            "-r",
            str(repo_dir),
            "-o",
            str(output_file),
            "-e",
            "py",
            "--list-only",
        ]
    )
    captured_flat = capsys.readouterr()
    assert captured_flat.out == "main.py\npkg/core.py\n"
    assert not output_file.exists()

    main(
        [
            "-r",
            str(repo_dir),
            "-o",
            str(output_file),
            "-e",
            "py",
            "--list-only",
            "--tree",
        ]
    )
    captured_tree = capsys.readouterr()
    assert captured_tree.out == (
        "demo_repo/\n"
        "├── main.py\n"
        "└── pkg/\n"
        "    └── core.py\n"
    )
    assert not output_file.exists()


def test_main_list_only_tree_with_default_cwd(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "app.py").write_text("print('hi')\n", encoding="utf-8")

    main(["--list-only", "--tree"])

    captured = capsys.readouterr()
    assert captured.out == "./\n└── app.py\n"
    assert not (tmp_path / DEFAULT_OUTPUT_FILENAME).exists()


def test_main_tree_without_list_only_exits_with_usage_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--tree"])

    assert exc_info.value.code == 2
    captured = capsys.readouterr()
    assert "--tree can only be used together with --list-only" in captured.err


def test_main_save_config_without_running_and_autoload(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "keep.py").write_text("KEEP_PY = True\n", encoding="utf-8")
    (tmp_path / "skip.md").write_text("# skip\n", encoding="utf-8")

    main(["-e", "py", "-o", "saved_snapshot.txt", "--save-config"])

    config_file = tmp_path / DEFAULT_CONFIG_FILENAME
    snapshot_file = tmp_path / "saved_snapshot.txt"
    assert config_file.exists()
    assert not snapshot_file.exists()

    captured = capsys.readouterr()
    assert f"Configuration saved to {DEFAULT_CONFIG_FILENAME}" in captured.out

    saved_data = json.loads(config_file.read_text(encoding="utf-8"))
    assert saved_data == {
        "root_dir": ".",
        "output_file": "saved_snapshot.txt",
        "allowed_extensions": ["py"],
    }

    # Running with no flags auto-loads .repo-dump.json
    main([])
    assert snapshot_file.exists()
    result = snapshot_file.read_text(encoding="utf-8")
    assert "KEEP_PY = True" in result
    assert "# skip" not in result


def test_main_cli_flags_override_config_and_no_config_ignores_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "app.py").write_text("PY_DATA\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("MD_DATA\n", encoding="utf-8")

    config_file = tmp_path / DEFAULT_CONFIG_FILENAME
    config_file.write_text(
        json.dumps(
            {
                "allowed_extensions": ["py"],
                "output_file": "from_config.txt",
                "list_only": True,
                "tree": True,
            }
        ),
        encoding="utf-8",
    )

    # Auto-loaded config runs in tree list-only mode
    main([])
    captured_tree = capsys.readouterr()
    assert captured_tree.out == "./\n└── app.py\n"
    assert not (tmp_path / "from_config.txt").exists()

    # CLI flags override config (--no-list-only disables list-only & inherited tree)
    main(["--no-list-only", "-e", "md", "-o", "from_cli.txt"])
    cli_output = tmp_path / "from_cli.txt"
    assert cli_output.exists()
    cli_result = cli_output.read_text(encoding="utf-8")
    assert "MD_DATA" in cli_result
    assert "PY_DATA" not in cli_result

    # --no-config ignores .repo-dump.json completely
    main(["--no-config", "-o", "no_cfg.txt"])
    no_cfg_result = (tmp_path / "no_cfg.txt").read_text(encoding="utf-8")
    assert "PY_DATA" in no_cfg_result
    assert "MD_DATA" in no_cfg_result


def test_main_explicit_config_save_and_load(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "module.py").write_text("MOD = 1\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("TXT = 1\n", encoding="utf-8")

    custom_cfg = tmp_path / "configs" / "python_only.json"
    main(["--config", str(custom_cfg), "-e", "py", "--list-only", "--save-config"])
    assert custom_cfg.exists()
    capsys.readouterr()

    main(["--config", str(custom_cfg)])
    captured = capsys.readouterr()
    assert captured.out == "module.py\n"


def test_main_config_flag_conflicts_and_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_conflict_1:
        main(["--config", "a.json", "--no-config"])
    assert exc_conflict_1.value.code == 2
    assert "--config and --no-config" in capsys.readouterr().err

    with pytest.raises(SystemExit) as exc_conflict_2:
        main(["--save-config", "--no-config"])
    assert exc_conflict_2.value.code == 2
    assert "--save-config and --no-config" in capsys.readouterr().err

    with pytest.raises(SystemExit) as exc_invalid_save:
        main(["--tree", "--save-config"])
    assert exc_invalid_save.value.code == 2
    assert "--tree can only be used together with --list-only" in capsys.readouterr().err
    assert not (tmp_path / DEFAULT_CONFIG_FILENAME).exists()

    with pytest.raises(SystemExit) as exc_missing_cfg:
        main(["--config", str(tmp_path / "missing.json")])
    assert exc_missing_cfg.value.code == 1
    assert "Config file not found" in capsys.readouterr().err


def test_main_exits_with_error_on_missing_ignore_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing_file = tmp_path / "missing.gitignore"

    with pytest.raises(SystemExit) as exc_info:
        main(["-r", str(tmp_path), "--exclude-from-files", str(missing_file)])

    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "Ignore file not found" in captured.err


@pytest.mark.parametrize("flag", ["-v", "--version"])
def test_main_prints_version_and_exits(
    flag: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main([flag])

    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert captured.out == f"repo-dump {__version__}\n"