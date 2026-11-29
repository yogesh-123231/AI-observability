import json
from datetime import datetime

from pydantic import BaseModel


class DateTimeEncoder(json.JSONEncoder):
    """JSON encoder that can serialise datetime objects (used for Redis caching)."""

    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


class SampleData(BaseModel):
    name: str
    value: int
