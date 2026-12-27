"""Each uploaded dataset has its own catalogue collections; everything else is shared."""
ALLERGENS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}


class Scoped:
    def __init__(self, db, dataset_id: str | None):
        self._db, self.dataset_id = db, dataset_id

    def __getattr__(self, name):
        if self.dataset_id and name in ("restaurants", "dishes"):
            return self._db[f"{name}__{self.dataset_id}"]
        return getattr(self._db, name)


def dataset_of(db) -> str | None:
    return db.dataset_id if isinstance(db, Scoped) else None
