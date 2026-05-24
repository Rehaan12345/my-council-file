from app.sync_utils import compute_files_to_delete


def test_compute_files_to_delete_only_removes_missing_recent_files() -> None:
    existing = {"26-0001", "26-0002", "26-0003"}
    authoritative = {"26-0002", "26-0004"}

    assert compute_files_to_delete(existing, authoritative) == {"26-0001", "26-0003"}
