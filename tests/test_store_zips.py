from grifo.ports.act_repository import SaveResult
from grifo.use_cases.store_zips import store_zips


class FakeRepository:
    def __init__(self):
        self.batches = []

    def save(self, acts):
        self.batches.append(list(acts))
        return SaveResult(new=len(acts))


def test_saves_the_acts_of_each_zip_and_sums_the_results(tmp_path):
    for name in ("a.zip", "b.zip"):
        (tmp_path / name).write_bytes(name.encode())
    repo = FakeRepository()

    result = store_zips(sorted(tmp_path.glob("*.zip")), lambda content: [content, content], repo)

    assert repo.batches == [[b"a.zip", b"a.zip"], [b"b.zip", b"b.zip"]]
    assert result == SaveResult(new=4)
