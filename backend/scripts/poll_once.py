import json

from app.db import close_pool
from app.poller import poll_cfms

try:
    result = poll_cfms()
    print(json.dumps(result.model_dump(), indent=2))
finally:
    close_pool()
