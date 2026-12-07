import os
import subprocess
import sys


def main():
    if os.environ.get("POSTGRES_HOST"):
        from scripts.wait_for_database import main as wait

        wait()
    command = sys.argv[1:]
    if command and command[0] == "gunicorn":
        subprocess.check_call(
            [sys.executable, "manage.py", "collectstatic", "--noinput"]
        )
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
