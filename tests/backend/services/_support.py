from collections import defaultdict

from sqlalchemy import literal, select


class QueryResult:
    def __init__(self, *, rows=(), first=None, one_or_none=None):
        self.rows = list(rows)
        self.first_result = first
        self.one_or_none_result = one_or_none
        self.deleted = False
        self.filters = []
        self.joins = []
        self.outerjoins = []
        self.distinct_calls = 0

    def all(self):
        return self.rows

    def first(self):
        return self.first_result

    def one_or_none(self):
        return self.one_or_none_result

    def delete(self, **kwargs):
        self.deleted = True
        return 1

    def scalar_subquery(self):
        return select(literal(1)).scalar_subquery()

    def distinct(self):
        self.distinct_calls += 1
        return self

    def __getattr__(self, name):
        if name == "filter":
            return self._record(self.filters)
        if name == "join":
            return self._record(self.joins)
        if name == "outerjoin":
            return self._record(self.outerjoins)
        if name in {
            "correlate",
            "limit",
            "offset",
            "options",
            "order_by",
            "with_entities",
            "with_for_update",
        }:
            return lambda *args, **kwargs: self
        raise AttributeError(name)

    def _record(self, destination):
        def record(*args, **kwargs):
            destination.append((args, kwargs))
            return self

        return record


class ScriptedSession:
    def __init__(self, *query_results):
        self.query_results = list(query_results)
        self.added = []
        self.added_many = []
        self.deleted = []
        self.commits = 0
        self.rollbacks = 0
        self.flushes = 0
        self.refreshed = []
        self.queries = []
        self._next_ids = defaultdict(int)

    def query(self, *entities):
        self.queries.append(entities)
        if not self.query_results:
            raise AssertionError(f"Unexpected query: {entities!r}")
        return self.query_results.pop(0)

    def add(self, instance):
        self._assign_id(instance)
        self.added.append(instance)

    def add_all(self, instances):
        instances = list(instances)
        for instance in instances:
            self._assign_id(instance)
        self.added_many.extend(instances)

    def delete(self, instance):
        self.deleted.append(instance)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def flush(self):
        self.flushes += 1

    def refresh(self, instance):
        self.refreshed.append(instance)

    def _assign_id(self, instance):
        if hasattr(instance, "id") and instance.id is None:
            model = type(instance)
            self._next_ids[model] += 1
            instance.id = self._next_ids[model]
