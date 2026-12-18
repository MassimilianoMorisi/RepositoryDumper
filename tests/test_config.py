from pathlib import Path
import json

import pytest

from repository_dumper import DEFAULT_CONFIG_FILENAME, DumpConfig


def test_dump_config_save_and_reload_roundtrip(tmp_path: Path) -> None:
    assert DEFAULT_CONFIG_FILENAME == ".repo-dump.json"

    config_path = tmp_path / "nested" / DEFAULT_CONFIG_FILENAME
    original = DumpConfig(
        root_dir="src",
        output_file="snapshot.txt",
        allowed_extensions=["py", "toml"],
        exclude_extensions=["pyc"],
        exclude_files=["secrets.json"],
        exclude_folders=[".git", "node_modules"],
        exclude_from_files=[".gitignore", ".dumpignore"],
        list_only=True,
        tree=True,
    )

    saved_path = original.save(config_path)
    assert saved_path == config_path
    assert config_path.exists()

    raw = json.loads(config_path.read_text(encoding="utf-8"))
    assert raw == {
        "root_dir": "src",
        "output_file": "snapshot.txt",
        "allowed_extensions": ["py", "toml"],
        "exclude_extensions": ["pyc"],
        "exclude_files": ["secrets.json"],
        "exclude_folders": [".git", "node_modules"],
        "exclude_from_files": [".gitignore", ".dumpignore"],
        "list_only": True,
        "tree": True,
    }

    reloaded = DumpConfig.from_file(config_path)
    assert reloaded == original


def test_dump_config_to_dict_omits_unset_optional_fields() -> None:
    config = DumpConfig(allowed_extensions=["py"])
    assert config.to_dict() == {
        "root_dir": ".",
        "allowed_extensions": ["py"],
    }


def test_dump_config_with_overrides_precedence() -> None:
    base = DumpConfig(
        root_dir="backend",
        output_file="base.txt",
        allowed_extensions=["py", "md"],
        exclude_from_files=[".gitignore"],
        list_only=True,
        tree=True,
    )

    overridden = base.with_overrides(
        output_file="override.txt",
        allowed_extensions=["py"],
        tree=False,
    )
    assert overridden.root_dir == "backend"
    assert overridden.output_file == "override.txt"
    assert overridden.allowed_extensions == ["py"]
    assert overridden.exclude_from_files == [".gitignore"]
    assert overridden.list_only is True
    assert overridden.tree is False

    # Disabling list_only clears inherited tree unless --tree is explicitly set
    dump_mode = base.with_overrides(list_only=False)
    assert dump_mode.list_only is False
    assert dump_mode.tree is False


def test_dump_config_validation_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Config file not found"):
        DumpConfig.from_file(tmp_path / "missing.json")

    with pytest.raises(IsADirectoryError, match="is a directory"):
        DumpConfig.from_file(tmp_path)

    with pytest.raises(IsADirectoryError, match="is a directory"):
        DumpConfig().save(tmp_path)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON"):
        DumpConfig.from_file(bad_json)

    unknown_key = tmp_path / "unknown.json"
    unknown_key.write_text('{"unknown_flag": true}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown configuration key"):
        DumpConfig.from_file(unknown_key)

    wrong_list_type = tmp_path / "wrong_list.json"
    wrong_list_type.write_text('{"allowed_extensions": "py"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="must be a list of strings"):
        DumpConfig.from_file(wrong_list_type)

    wrong_bool_type = tmp_path / "wrong_bool.json"
    wrong_bool_type.write_text('{"list_only": 1}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="must be a boolean"):
        DumpConfig.from_file(wrong_bool_type)

    invalid_tree = tmp_path / "invalid_tree.json"
    invalid_tree.write_text('{"tree": true}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="'tree' cannot be true"):
        DumpConfig.from_file(invalid_tree)