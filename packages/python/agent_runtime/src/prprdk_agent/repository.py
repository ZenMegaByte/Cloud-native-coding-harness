import difflib
import os
import shutil
import subprocess
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from time import monotonic

from prprdk_agent.contracts import MAX_FILE_BYTES, MAX_SOURCE_BYTES, Proposal


class RepositoryError(RuntimeError):
    pass


@dataclass(frozen=True)
class Snapshot:
    commit: str
    files: dict[str, str]

    def apply(self, proposal: Proposal) -> dict[str, str]:
        files = self.files.copy()
        changed: set[str] = set()
        for edit in proposal.edits:
            if edit.path not in self.files or edit.path in changed:
                raise RepositoryError("Edits must target distinct allowlisted files")
            content = edit.content.encode("utf-8")
            if len(content) > MAX_FILE_BYTES or b"\0" in content or b"\r" in content:
                raise RepositoryError("Edits must fit the UTF-8 LF text limit")
            files[edit.path] = edit.content
            changed.add(edit.path)
        if (
            sum(len(content.encode("utf-8")) for content in files.values())
            > MAX_SOURCE_BYTES
        ):
            raise RepositoryError("Edited snapshot exceeds the source byte limit")
        return files

    def patch(self, files: dict[str, str]) -> str:
        chunks: list[str] = []
        for path, original in self.files.items():
            updated = files[path]
            if original == updated:
                continue
            chunks.append(f"diff --git a/{path} b/{path}\n")
            for line in difflib.unified_diff(
                list(StringIO(original)),
                list(StringIO(updated)),
                fromfile=f"a/{path}",
                tofile=f"b/{path}",
            ):
                if line.endswith("\n"):
                    chunks.append(line)
                else:
                    chunks.extend((line, "\n\\ No newline at end of file\n"))
        return "".join(chunks)


def read_snapshot(root: Path, paths: list[str], deadline: float) -> Snapshot:
    git = shutil.which("git")
    if git is None:
        raise RepositoryError("Git is required")

    def read(*arguments: str) -> bytes:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError
        try:
            return subprocess.run(
                [git, "-C", str(root), "--literal-pathspecs", *arguments],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=min(remaining, 3),
                env={
                    "PATH": os.defpath,
                    "LC_ALL": "C",
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_NO_LAZY_FETCH": "1",
                    "GIT_TERMINAL_PROMPT": "0",
                },
            ).stdout
        except subprocess.TimeoutExpired as error:
            raise TimeoutError from error
        except (OSError, subprocess.CalledProcessError) as error:
            raise RepositoryError(
                "Could not read the committed Git snapshot"
            ) from error

    commit = read("rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
    files: dict[str, str] = {}
    total_bytes = 0
    for path in paths:
        entry = read("ls-tree", "--full-tree", "-z", commit, "--", path).removesuffix(
            b"\0"
        )
        metadata, separator, stored_path = entry.partition(b"\t")
        if not separator or stored_path != path.encode("ascii"):
            raise RepositoryError("Each allowed path must name a committed file")
        mode, kind, object_id = metadata.decode("ascii").split()
        if mode not in {"100644", "100755"} or kind != "blob":
            raise RepositoryError("Only committed regular files can be edited")
        size = int(read("cat-file", "-s", object_id))
        total_bytes += size
        if size > MAX_FILE_BYTES or total_bytes > MAX_SOURCE_BYTES:
            raise RepositoryError("Committed snapshot exceeds the source byte limit")
        data = read("cat-file", "blob", object_id)
        if b"\0" in data or b"\r" in data:
            raise RepositoryError("Only UTF-8 LF text files can be edited")
        try:
            files[path] = data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise RepositoryError("Only UTF-8 LF text files can be edited") from error
    return Snapshot(commit, files)
