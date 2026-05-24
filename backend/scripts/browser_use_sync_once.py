import json
import sys

from app.authoritative_sync import authoritative_recent_sync, authoritative_recent_sync_from_session
from app.db import close_pool

try:
    if len(sys.argv) > 1:
        result = authoritative_recent_sync_from_session(sys.argv[1])
    else:
        result = authoritative_recent_sync()
    print(
        json.dumps(
            {
                **result.poll_result.model_dump(),
                "filesDeleted": result.files_deleted,
                "browserUseSessionId": result.browser_use_session_id,
                "browserUseStepCount": result.browser_use_step_count,
                "syncedFileCount": len(result.synced_file_numbers),
            },
            indent=2,
        )
    )
finally:
    close_pool()
