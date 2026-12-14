"""Run the shared full Django test selection on CI's disposable PostgreSQL service."""
import os
import subprocess
import sys

from verify_local import BACKEND_TEST_TARGETS


def main() -> int:
    if (os.environ.get("GITHUB_ACTIONS") != "true" or
            os.environ.get("FOOD_RESCUE_DB_TARGET") != "phase2_dev" or
            os.environ.get("FOOD_RESCUE_PG_NAME") != "food_rescue_phase2_dev" or
            os.environ.get("FOOD_RESCUE_PG_HOST", "localhost") not in {"localhost", "127.0.0.1"}):
        print("CI test runner requires the disposable GitHub Actions PostgreSQL target.", file=sys.stderr)
        return 2
    return subprocess.call([sys.executable, "manage.py", "test", *BACKEND_TEST_TARGETS,
                            "--noinput", "--verbosity", "2"])


if __name__ == "__main__":
    raise SystemExit(main())
