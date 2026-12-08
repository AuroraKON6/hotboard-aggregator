from pathlib import Path

import pytest

from hotboard.storage import LocalStorage, StorageError


def test_local_storage_round_trip(tmp_path):
    storage = LocalStorage(tmp_path)
    value = {"title": "中文热点", "items": [1, 2, 3]}

    storage.write_json("latest/board.json", value)

    assert storage.read_json("latest/board.json") == value


@pytest.mark.parametrize("key", ["../secret.json", "/absolute.json"])
def test_local_storage_rejects_escaping_keys(tmp_path, key):
    storage = LocalStorage(tmp_path)

    with pytest.raises(StorageError):
        storage.write_json(key, {})

