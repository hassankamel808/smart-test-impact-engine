import argparse
import json
import subprocess
from pathlib import Path


def run_git_command(repo_path, *args):
    result = subprocess.run(
        # Without this, non-ASCII paths come back quoted and escaped.
        ["git", "-C", str(repo_path), "-c", "core.quotePath=false", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed in {repo_path}:\n{result.stderr.strip()}"
        )

    return result.stdout.strip()

def resolve_commit(repo_path, revision):
    """
    Resolve a Git revision (HEAD, branch, tag, or SHA)
    into its full immutable commit SHA.
    """

    commit_sha = run_git_command(
        repo_path,
        "rev-parse",
        "--verify",
        f"{revision}^{{commit}}"
    )

    if (
        len(commit_sha) not in (40, 64)
        or not all(char in "0123456789abcdef" for char in commit_sha.lower())
    ):
        raise ValueError(
            f"Invalid full commit SHA returned for revision '{revision}': "
            f"{commit_sha}"
        )

    return commit_sha

def get_changed_files(repo_path, base_commit, head_commit):
    output = run_git_command(
        repo_path,
        "diff",
        "--name-status",
        "-M",
        base_commit,
        head_commit
    )

    changed_files = []

    for line in output.splitlines():
        parts = line.split("\t")

        if len(parts) < 2:
            continue

        status_code = parts[0]

        if status_code == "A":
            changed_files.append({
                "file": parts[1],
                "status": "added"
            })

        # "T" is a file type change (e.g. file to symlink); never drop it.
        elif status_code in ("M", "T"):
            changed_files.append({
                "file": parts[1],
                "status": "modified"
            })

        elif status_code == "D":
            changed_files.append({
                "file": parts[1],
                "status": "deleted"
            })

        elif status_code.startswith("R"):
            if len(parts) < 3:
                raise ValueError(
                    f"Invalid rename entry returned by Git: {line}"
                )

            similarity = status_code[1:]

            changed_files.append({
                "file": parts[2],
                "status": "renamed",
                "old_path": parts[1],
                "new_path": parts[2],
                "similarity": int(similarity) if similarity.isdigit() else None,

                # Backward compatibility with existing consumers
                "old_file": parts[1]
            })

    return changed_files


def generate_summary(changed_files):
    summary = {
        "modified": 0,
        "added": 0,
        "deleted": 0,
        "renamed": 0
    }

    for file in changed_files:
        status = file["status"]

        if status in summary:
            summary[status] += 1

    return summary


def generate_report(repo_path, base_commit, head_commit):

    # Keep the original references for traceability
    base_ref = base_commit
    head_ref = head_commit

    # Resolve both references into immutable commit SHAs
    base_commit = resolve_commit(repo_path, base_commit)
    head_commit = resolve_commit(repo_path, head_commit)

    changed_files = get_changed_files(
        repo_path,
        base_commit,
        head_commit
    )

    report = {
        "repository": Path(repo_path).name,

        # Original references
        "base_ref": base_ref,
        "head_ref": head_ref,

        # Resolved immutable commit SHAs
        "base_commit": base_commit,
        "head_commit": head_commit,

        "changed_files": changed_files,
        "summary": generate_summary(changed_files)
    }

    return report

# def main():
#     parser = argparse.ArgumentParser(
#         description="Detect changed files between Git revisions."
#     )

#     parser.add_argument(
#         "--repo",
#         default="../e-commerce",
#         help="Path to Git repository"
#     )

#     parser.add_argument(
#         "--base",
#         # required=True,
#           default="HEAD~1",
#         help="Base commit SHA"
#     )

#     parser.add_argument(
#         "--head",
#         default="HEAD",
#         help="Head commit SHA (default: HEAD)"
#     )

#     parser.add_argument(
#         "--output",
#         default="../output/change_report.json",
#         help="Output JSON file"
#     )

#     args = parser.parse_args()

#     repo_path = Path(args.repo).resolve()

#     report = generate_report(
#         repo_path,
#         args.base,
#         args.head
#     )

#     output_path = Path(args.output).resolve()

#     with open(output_path, "w", encoding="utf-8") as file:
#         json.dump(
#             report,
#             file,
#             indent=4,
#             ensure_ascii=False
#         )

#     print("Change detection completed.")
#     print(f"Modified: {report['summary']['modified']}")
#     print(f"Added: {report['summary']['added']}")
#     print(f"Deleted: {report['summary']['deleted']}")
#     print(f"Renamed: {report['summary']['renamed']}")
#     print(f"Report saved to: {output_path}")


# if __name__ == "__main__":
#     main()


def run_phase1(repo_path, base_commit, head_commit, output_path):

    repo_path = Path(repo_path).resolve()

    report = generate_report(
        repo_path,
        base_commit,
        head_commit
    )

    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("Phase 1 completed.")
    print(f"Changed files: {len(report['changed_files'])}")
    print(f"Report saved to: {output_path}")

    return report
