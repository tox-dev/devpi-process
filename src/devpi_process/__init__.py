"""Devpi PyPI to test with."""  # simplint: ignore[unused-dependency]  # Provide the devpi commands it runs.

from __future__ import annotations

__lazy_modules__ = [
    "ipaddress",
    "logging",
    "pathlib",
    "secrets",
    "socket",
    "string",
    "subprocess",
    "sysconfig",
    "threading",
    f"{__spec__.parent}._version",  # ty: ignore[missing-union-attribute]  # imported modules have a spec
]

import ipaddress
import secrets
import socket
import string
import sys
import sysconfig
from logging import getLogger
from pathlib import Path
from subprocess import PIPE, Popen, run  # ruff:ignore[suspicious-subprocess-import]  # runs the devpi executables
from threading import Thread
from typing import IO, TYPE_CHECKING, cast

from ._version import __version__

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from types import TracebackType
    from typing import Self


class Index:  # ruff:ignore[non-empty-init-module]  # simplint: ignore[definition-before-use]  # Original public path.
    """Index."""

    def __init__(self, base_url: str, name: str, user: str, client_cmd_base: list[str]) -> None:
        """
        Create index.

        :param base_url: server URL up to the user segment, the index URL is built from it
        :param name: name for the index server
        :param user: the username to use
        :param client_cmd_base: the devpi client command, with its client directory, that runs index commands
        """
        self._client_cmd_base = client_cmd_base
        self._server_url = base_url
        self.name = name
        self.user = user

    def __repr__(self) -> str:
        """Return the repr of the index."""
        return f"{self.__class__.__name__}(url={self.url})"

    @property
    def url(self) -> str:
        """The URL to the index server."""
        return f"{self._server_url}/{self.name}/+simple/"

    def use(self) -> None:
        """Use this index server."""
        _check_call([*self._client_cmd_base, "use", f"{self.user}/{self.name}"])

    def upload(self, *files: Path) -> None:
        """
        Upload packages to the index.

        :param files: the files to upload
        """
        _check_call(self._client_cmd_base + ["upload", "--index", self.name] + [str(i) for i in files])


def _check_call(cmd: list[str]) -> None:  # ruff:ignore[non-empty-init-module]  # Keep the helper local to the public classes.
    run(cmd, check=True, capture_output=True)  # ruff:ignore[subprocess-without-shell-equals-true] argument list


class IndexServer:  # ruff:ignore[non-empty-init-module]  # Preserve the original public module path.
    """
    A PyPI index server locally.

    :ivar host: host the server is reached at, defaulting to localhost unless overridden via ``start_args``
    :ivar port: TCP port the server listens on, picked freely unless overridden via ``start_args``
    """

    def __init__(
        self,
        path: Path,
        # Preserve the public positional argument.
        with_root_pypi: bool = False,  # ruff:ignore[boolean-type-hint-positional-argument, boolean-default-value-positional-argument]
        start_args: Sequence[str] | None = None,
    ) -> None:
        """
        Create the local index server.

        :param path: the path where to host files
        :param with_root_pypi: access to upstream PyPI
        :param start_args: additional server arguments, including ``--host`` and ``--port`` or ``--listen``
        :raises ValueError: if the address is invalid or has no fixed port
        """
        self.path = path
        self._with_root_pypi = with_root_pypi

        arguments = tuple(start_args or ())
        self.host, port = self._parse_start_args(arguments)
        self._server_options = arguments, port is None
        if port is None:
            ipv6 = ":" in self.host
            with socket.socket(socket.AF_INET6 if ipv6 else socket.AF_INET) as sock:
                sock.bind(("::1" if ipv6 else "127.0.0.1", 0))
                self.port = int(sock.getsockname()[1])
        else:
            self.port = port
        self._passwd = "".join(secrets.choice(string.ascii_letters) for _ in range(8))

        scripts_dir = sysconfig.get_path("scripts")
        if scripts_dir is None:
            msg = "could not get scripts folder of host interpreter"
            raise RuntimeError(msg)
        self._scripts = Path(scripts_dir)

        self._server_dir = self.path / "server"
        self._client_dir = self.path / "client"
        self._indexes: dict[str, Index] = {}
        self._process: Popen[str] | None = None
        self._stdout_drain: Thread | None = None

    def _parse_start_args(self, arguments: Sequence[str]) -> tuple[str, int | None]:
        host = "localhost"
        port = None
        listeners: list[str] = []
        args = iter(arguments)
        for arg in args:
            if arg == "--":
                break
            option, separator, value = arg.partition("=")
            if option not in {"--host", "--port", "--listen"}:
                continue
            if not separator:
                value = next(args, "")
            if not value.strip() or value.startswith("-"):
                msg = f"invalid {option} value in start_args: {value!r}"
                raise ValueError(msg)
            if option == "--host":
                host = value
            elif option == "--port":
                port = self._parse_port(value, allow_zero=False)
            else:
                listeners.extend(value.split())
        if not listeners:
            return self._client_host(host), port
        if host != "localhost" or port not in {None, 3141}:
            msg = "start_args cannot combine --listen with a custom --host or --port"
            raise ValueError(msg)
        return self._parse_listeners(listeners)

    @staticmethod
    def _parse_port(value: str, *, allow_zero: bool) -> int:
        max_port = 65535
        if value.isascii() and value.isdecimal() and (0 if allow_zero else 1) <= (port := int(value)) <= max_port:
            return port
        msg = f"invalid port in start_args: {value!r}"
        raise ValueError(msg)

    @staticmethod
    def _client_host(value: str) -> str:
        host = value[1:-1] if value.startswith("[") and value.endswith("]") else value
        if host == "*":
            return "localhost"
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            if host and not any(char in "[]:/?#@%" or char.isspace() for char in host):
                return host
        else:
            if isinstance(address, ipaddress.IPv4Address):
                return "127.0.0.1" if address.is_unspecified else host
            if address.is_unspecified or address.is_loopback:
                return "::1"
            if address.scope_id is None:
                return host
        msg = f"invalid host in start_args: {value!r}"
        raise ValueError(msg)

    @classmethod
    def _parse_listeners(cls, listeners: list[str]) -> tuple[str, int]:
        endpoint = None
        for listener in listeners:
            host, separator, port = listener.rpartition(":")
            if not separator or "]" in port:
                host, port = listener, "8080"  # Waitress defaults to 8080 when --listen omits the port.
            client_host = cls._client_host(host)
            number = cls._parse_port(port, allow_zero=True)
            if endpoint is None and number:
                endpoint = client_host, number
        if endpoint is None:
            msg = "start_args --listen must include at least one non-zero port"
            raise ValueError(msg)
        return endpoint

    def __enter__(self) -> Self:
        """Start the index server."""
        try:
            self._create_and_start_server()
            self._setup_client()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def _create_and_start_server(self) -> None:
        self._server_dir.mkdir(exist_ok=True)
        server_at = str(self._server_dir)
        # 1. create the server
        cmd = [self._exe("devpi-init"), "--serverdir", server_at]
        cmd.extend(("--role", "standalone", "--root-passwd", self._passwd))
        if self._with_root_pypi is False:
            cmd.append("--no-root-pypi")
        _check_call(cmd)
        # 2. start the server
        arguments, choose_port = self._server_options
        port_args = ("--port", str(self.port)) if choose_port else ()
        cmd = [self._exe("devpi-server"), "--serverdir", server_at, *port_args, *arguments]
        self._process = Popen(cmd, stdout=PIPE, universal_newlines=True)  # ruff:ignore[subprocess-without-shell-equals-true]  # no shell, argument list only
        stdout = self._drain_stdout()
        for line in stdout:
            if "serving at url" in line:

                def _keep_draining() -> None:
                    for _ in stdout:
                        pass

                # important to keep draining the stdout, otherwise once the buffer is full Windows blocks the process
                self._stdout_drain = Thread(target=_keep_draining, name="tox-test-stdout-drain")
                self._stdout_drain.start()
                break
        else:
            msg = f"devpi server at {self._server_dir} exited before it was ready"
            raise RuntimeError(msg)

    def _exe(self, name: str) -> str:
        return str(self._scripts / f"{name}{'.exe' if sys.platform == 'win32' else ''}")

    def _drain_stdout(self) -> Iterator[str]:
        process = cast("Popen[str]", self._process)
        stdout = cast("IO[str]", process.stdout)
        while True:
            if process.poll() is not None:
                getLogger(__name__).error("devpi server with pid %s at %s died", process.pid, self._server_dir)
                break
            yield stdout.readline()

    def _setup_client(self) -> None:
        self._client_dir.mkdir(exist_ok=True)
        base = ["--clientdir", str(self._client_dir)]
        _check_call([self._exe("devpi"), "use", *base, self.url])
        _check_call([self._exe("devpi"), "login", *base, self.user, "--password", self._passwd])

    @property
    def url(self) -> str:
        """URL to the index server."""
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host}:{self.port}"

    @property
    def user(self) -> str:
        """Username of the index server."""
        return "root"

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """
        Stop the index server.

        :param exc_type: type of the exception leaving the block, or None
        :param exc_val: the exception leaving the block, or None
        :param exc_tb: traceback of that exception, or None
        """
        if self._process is not None:
            self._process.terminate()
        if self._stdout_drain is not None and self._stdout_drain.is_alive():
            self._stdout_drain.join()
        if self._process is not None:
            self._process.wait()
            cast("IO[str]", self._process.stdout).close()

    def __repr__(self) -> str:
        """Return the repr of the index server."""
        return f"{self.__class__.__name__}(url={self.url}, indexes={list(self._indexes)})"

    def create_index(self, name: str, *args: str) -> Index:
        """
        Create an index on the server.

        :param name: with name
        :param args: additional arguments
        :returns: the created index
        :raises ValueError: when an index with this name already exists
        """
        if name in self._indexes:
            msg = f"index {name} already exists"
            raise ValueError(msg)
        base = [self._exe("devpi"), "--clientdir", str(self._client_dir)]
        _check_call([*base, "index", "-c", name, *args])
        index = Index(f"{self.url}/{self.user}", name, self.user, base)
        self._indexes[name] = index
        return index


__all__ = [
    "Index",
    "IndexServer",
    "__version__",
]
