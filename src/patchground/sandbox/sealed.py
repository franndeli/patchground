"""Sealed layers: files kept inside an engine image instead of on the host filesystem.

An agent session seals its hidden checks so that nothing under the session folder holds them.
``seal_layer`` copies a directory into a never-started container created from the challenge image
and commits it as a tagged image; ``unseal_layer`` copies the directory back out of a never-started
container of that image into a caller-owned private folder. No container is ever started, so no
challenge code runs while sealing or unsealing.
"""

from __future__ import annotations

import contextlib
import io
import os
import stat
import tarfile
import time
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

import docker.errors
import requests
import urllib3.exceptions
from docker import DockerClient
from docker.models.containers import Container

from patchground.sandbox._engine import connect
from patchground.sandbox.errors import SandboxError
from patchground.sandbox.run import LABELS, RUN_GID, RUN_UID, _collect, _tarinfo

SEALED_ROOT = "patchground-sealed"
SEALED_REPOSITORY = "patchground-sealed"
MAX_SEALED_BYTES = 64 * 1024**2

_ENGINE_ERRORS = (
    docker.errors.DockerException,
    requests.exceptions.RequestException,
    urllib3.exceptions.HTTPError,
)


def _sealed_tar(layer: Path) -> bytes:
    now = time.time()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
        tar.addfile(_tarinfo(f"{SEALED_ROOT}/", 0o755, now, is_dir=True))
        for rel, (path, is_dir) in sorted(_collect(layer).items()):
            st = path.stat()
            mode = stat.S_IMODE(st.st_mode) & 0o755
            if is_dir:
                tar.addfile(_tarinfo(f"{SEALED_ROOT}/{rel}/", mode, st.st_mtime, is_dir=True))
                continue
            with path.open("rb") as handle:
                info = _tarinfo(
                    f"{SEALED_ROOT}/{rel}", mode, st.st_mtime, size=st.st_size, is_dir=False
                )
                tar.addfile(info, handle)
    return buffer.getvalue()


def _holder(client: DockerClient, image_id: str) -> Container:
    try:
        return client.containers.create(
            image_id,
            ["true"],
            entrypoint=["/bin/true"],
            network_mode="none",
            user=f"{RUN_UID}:{RUN_GID}",
            labels=LABELS,
        )
    except docker.errors.ImageNotFound as exc:
        raise SandboxError(f"image not found: {image_id}") from exc


def seal_layer(image_id: str, layer: Path, *, tag: str) -> str:
    """Commit ``layer`` into a new image derived from ``image_id``; return the new image id.

    The image is tagged ``patchground-sealed:<tag>`` so engine-wide pruning of dangling images
    keeps it. Raises :class:`SandboxError` for unreadable layers, links or engine failures.
    """
    try:
        archive = _sealed_tar(layer)
    except OSError as exc:
        raise SandboxError(f"cannot read files to seal: {exc}") from exc
    client = connect()
    holder: Container | None = None
    try:
        holder = _holder(client, image_id)
        if not holder.put_archive("/", archive):
            raise SandboxError("could not copy files into the sealed image")
        image = holder.commit(repository=SEALED_REPOSITORY, tag=tag)
        identifier = image.id
        if not identifier:
            raise SandboxError("engine returned a sealed image without an id")
        return str(identifier)
    except _ENGINE_ERRORS as exc:
        raise SandboxError(f"sealing failed: {exc}") from exc
    finally:
        if holder is not None:
            with contextlib.suppress(*_ENGINE_ERRORS):
                holder.remove(force=True)
        client.close()


def _safe_member(member: tarfile.TarInfo) -> PurePosixPath | None:
    name = PurePosixPath(member.name)
    if name.is_absolute() or ".." in name.parts or not name.parts or name.parts[0] != SEALED_ROOT:
        raise SandboxError("sealed archive contains an unsafe path")
    if not (member.isdir() or member.isreg()):
        raise SandboxError("sealed archive contains a link or special file")
    relative = PurePosixPath(*name.parts[1:])
    return relative if relative.parts else None


def _extract(chunks: Iterable[bytes], destination: Path) -> None:
    buffer = io.BytesIO()
    for chunk in chunks:
        buffer.write(chunk)
        if buffer.tell() > MAX_SEALED_BYTES:
            raise SandboxError(f"sealed files exceed {MAX_SEALED_BYTES} bytes")
    buffer.seek(0)
    with tarfile.open(fileobj=buffer, mode="r:") as tar:
        for member in tar.getmembers():
            relative = _safe_member(member)
            if relative is None:
                continue
            target = destination.joinpath(*relative.parts)
            if member.isdir():
                target.mkdir(mode=0o700, parents=True, exist_ok=True)
                continue
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            source = tar.extractfile(member)
            if source is None:
                raise SandboxError("sealed archive member could not be read")
            descriptor = os.open(
                target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, member.mode & 0o755
            )
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(source.read())


def unseal_layer(sealed_image_id: str, destination: Path) -> None:
    """Copy the sealed directory of ``sealed_image_id`` into the empty folder ``destination``.

    Only regular files and directories under the sealed root are accepted; anything else is a
    :class:`SandboxError`. A missing image is an environment error, never a reason to rebuild.
    """
    if any(destination.iterdir()):
        raise SandboxError("unseal destination must be empty")
    client = connect()
    holder: Container | None = None
    try:
        holder = _holder(client, sealed_image_id)
        chunks, _ = holder.get_archive(f"/{SEALED_ROOT}")
        _extract(chunks, destination)
    except (tarfile.TarError, OSError) as exc:
        raise SandboxError(f"sealed files could not be restored: {exc}") from exc
    except _ENGINE_ERRORS as exc:
        raise SandboxError(f"unsealing failed: {exc}") from exc
    finally:
        if holder is not None:
            with contextlib.suppress(*_ENGINE_ERRORS):
                holder.remove(force=True)
        client.close()
