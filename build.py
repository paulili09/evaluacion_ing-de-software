import os
import subprocess
import sys


if os.getenv("VERCEL_ENV") == "production":
    subprocess.run(
        [sys.executable, "manage.py", "migrate", "--noinput"],
        check=True,
    )
