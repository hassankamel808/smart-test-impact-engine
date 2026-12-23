"""Read file contents from specific Git commits using the Git CLI."""
import subprocess



def get_file_content(repo_path, commit, file_path):
    """Return file text at commit, or None if the path does not exist at that commit."""
    if not commit or not file_path:
        return None

    result = subprocess.run(
        ["git", "show", f"{commit}:{file_path}"],
        cwd=repo_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        return None
    return result.stdout
