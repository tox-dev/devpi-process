from __future__ import annotations

import gc
import socket
import sysconfig
import warnings
from contextlib import ExitStack, closing, suppress
from http import HTTPStatus
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import TYPE_CHECKING, get_type_hints

import pytest
from httpx import get

from devpi_process import Index, IndexServer, __version__

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import FunctionType, ModuleType


def test_version() -> None:
    assert __version__ is not None


def test_index_upload_type_hints() -> None:
    assert get_type_hints(Index.upload)["files"] is Path


def test_public_class_module_paths() -> None:
    assert (Index.__module__, IndexServer.__module__) == ("devpi_process", "devpi_process")


@pytest.mark.parametrize(
    "method",
    [
        pytest.param(Index.use, id="index-use"),
        pytest.param(Index.upload, id="index-upload"),
        pytest.param(IndexServer.__enter__, id="server-enter"),
        pytest.param(IndexServer.create_index, id="server-create-index"),
    ],
)
def test_public_method_module_paths(method: FunctionType) -> None:
    assert method.__module__ == "devpi_process"
    assert Path(method.__code__.co_filename).name == "__init__.py"


@pytest.fixture(scope="session")
def demo_backend() -> ModuleType:
    spec = spec_from_file_location("demo_pkg_inline.build", str(Path(__file__).parent / "demo_pkg_inline" / "build.py"))
    assert spec is not None
    build = module_from_spec(spec)
    loader = spec.loader
    assert loader is not None
    loader.exec_module(build)
    return build


@pytest.fixture(scope="session")
def demo_artifacts(tmp_path_factory: pytest.TempPathFactory, demo_backend: ModuleType) -> tuple[Path, Path]:
    base = tmp_path_factory.mktemp("wheel")
    return base / demo_backend.build_wheel(str(base)), base / demo_backend.build_sdist(str(base))


def test_demo_backend_requires_no_extra_build_dependencies(demo_backend: ModuleType) -> None:
    assert demo_backend.get_requires_for_build_wheel() == []
    assert demo_backend.get_requires_for_build_sdist() == []


def test_create_server(tmp_path: Path, demo_artifacts: tuple[Path, Path]) -> None:
    with IndexServer(tmp_path) as server:
        assert repr(server)
        state = get(server.url).json()["result"]["root"]
        assert (state["username"], state["indexes"]) == ("root", {})

        server.create_index("base")

        test = server.create_index("test", f"bases={server.user}/base")
        assert repr(test)

        state = get(server.url).json()["result"]["root"]
        assert state["indexes"].keys() == {"test", "base"}

        root = get(test.url).text
        assert "demo-pkg-inline" not in root

        test.use()
        test.upload(*demo_artifacts)
        root = get(test.url).text
        assert "demo-pkg-inline" in root

        pkg = get(f"{test.url}demo-pkg-inline/").text
        assert demo_artifacts[0].name in pkg
        assert demo_artifacts[1].name in pkg


def test_create_server_with_pypi(tmp_path: Path) -> None:
    with IndexServer(tmp_path, with_root_pypi=True) as server:
        state = get(server.url).json()["result"]["root"]
        assert state["indexes"].keys() == {"pypi"}


def test_create_server_start_args(tmp_path: Path) -> None:
    with IndexServer(tmp_path, start_args=["--host", "127.0.0.1"]) as server:
        assert (server.host, server.url) == ("127.0.0.1", f"http://127.0.0.1:{server.port}")
        response = get(f"{server.url}/+status", headers={"Accept": "application/json"})
        assert response.status_code == HTTPStatus.OK
        assert response.json()["result"]["host"] == "127.0.0.1"


@pytest.mark.parametrize(
    ("start_args", "expected_host", "expected_url_prefix"),
    [
        pytest.param(["--host", "localhost"], "localhost", "http://localhost:", id="host-name"),
        pytest.param(["--host", "127.0.0.2"], "127.0.0.2", "http://127.0.0.2:", id="host-space"),
        pytest.param(["--host=127.0.0.2"], "127.0.0.2", "http://127.0.0.2:", id="host-equals"),
        pytest.param(["--host", "::1"], "::1", "http://[::1]:", id="host-ipv6"),
        pytest.param(["--host=[::1]"], "::1", "http://[::1]:", id="host-ipv6-bracketed"),
        pytest.param(["--host", "::1%0"], "::1", "http://[::1]:", id="host-ipv6-loopback-scoped"),
        pytest.param(["--host", "2001:db8::1"], "2001:db8::1", "http://[2001:db8::1]:", id="host-ipv6-global"),
        pytest.param(
            ["--host", "0.0.0.0"],  # ruff:ignore[hardcoded-bind-all-interfaces]  # wildcard host under test
            "127.0.0.1",
            "http://127.0.0.1:",
            id="host-wildcard-v4",
        ),
        pytest.param(["--host", "::"], "::1", "http://[::1]:", id="host-wildcard-v6"),
        pytest.param(["--host", "::0"], "::1", "http://[::1]:", id="host-wildcard-v6-short-zero"),
        pytest.param(["--host", "0:0:0:0:0:0:0:0"], "::1", "http://[::1]:", id="host-wildcard-v6-expanded"),
        pytest.param(["--host", "*"], "localhost", "http://localhost:", id="host-wildcard-star"),
        pytest.param(
            ["--threads", "2", "--", "--port", "14513", "--host", "127.0.0.2"],
            "localhost",
            "http://localhost:",
            id="double-dash-stops-parsing",
        ),
    ],
)
def test_start_args_host_and_terminator(
    tmp_path: Path,
    start_args: list[str],
    expected_host: str,
    expected_url_prefix: str,
) -> None:
    server = IndexServer(tmp_path, start_args=start_args)
    assert (server.host, server.url) == (expected_host, f"{expected_url_prefix}{server.port}")
    max_port = 65535
    assert 1 <= server.port <= max_port


@pytest.mark.parametrize(
    "start_args",
    [
        pytest.param(["--host"], id="dangling-host"),
        pytest.param(["--host", "--port", "14510"], id="host-followed-by-option"),
        pytest.param(["--host", "--"], id="host-followed-by-terminator"),
        pytest.param(["--host", "--port", "14510", "--host", "127.0.0.1"], id="missing-host-before-valid-host"),
        pytest.param(["--host", ""], id="empty-host"),
        pytest.param(["--host", "[]"], id="empty-bracket-host"),
        pytest.param(["--host", "fe80::1%eth0"], id="scoped-ipv6-link-local-host"),
        pytest.param(["--listen", "[fe80::1%eth0]:14510"], id="scoped-ipv6-link-local-listen"),
        pytest.param(["--port"], id="dangling-port"),
        pytest.param(["--port", "--threads", "2"], id="port-followed-by-option"),
        pytest.param(["--port", "--"], id="port-followed-by-terminator"),
        pytest.param(["--port", "bad"], id="invalid-port"),
        pytest.param(["--port", "0"], id="zero-port"),
        pytest.param(["--port", "-1"], id="negative-port"),
        pytest.param(["--port", "70000"], id="overflow-port"),
        pytest.param(["--listen"], id="dangling-listen"),
        pytest.param(["--listen", "--threads", "2"], id="listen-followed-by-option"),
        pytest.param(["--listen", "--"], id="listen-followed-by-terminator"),
        pytest.param(["--listen", ""], id="empty-listen"),
        pytest.param(["--listen", "   "], id="whitespace-listen"),
        pytest.param(["--listen", ":14510"], id="listen-empty-host"),
        pytest.param(["--listen", ":14510 127.0.0.1:14511"], id="listen-empty-host-first"),
        pytest.param(["--listen", "127.0.0.1:14511 :14510"], id="listen-empty-host-second"),
        pytest.param(["--listen", "[]"], id="listen-empty-brackets"),
        pytest.param(["--listen", "127.0.0.1:0"], id="listen-only-ephemeral-port-zero"),
        pytest.param(["--listen", "127.0.0.1:bad"], id="listen-invalid-port"),
        pytest.param(["--listen", "127.0.0.1:14_500"], id="listen-underscore-port"),
        pytest.param(["--listen", "127.0.0.1:+14500"], id="listen-signed-port"),
        pytest.param(["--listen", "127.0.0.1:\uff11\uff14\uff15\uff19\uff18"], id="listen-non-ascii-port"),
    ],
)
def test_start_args_rejects_invalid_address(tmp_path: Path, start_args: list[str]) -> None:
    with pytest.raises(ValueError, match="start_args"):
        IndexServer(tmp_path, start_args=start_args)


@pytest.mark.parametrize(
    ("start_args", "expected_host", "expected_port", "expected_url"),
    [
        pytest.param(["--port", "14500"], "localhost", 14500, "http://localhost:14500", id="port-space"),
        pytest.param(["--port=14501"], "localhost", 14501, "http://localhost:14501", id="port-equals"),
        pytest.param(
            ["--port", "14501", "--port", "14502"], "localhost", 14502, "http://localhost:14502", id="port-last-wins"
        ),
        pytest.param(
            ["--host", "127.0.0.2", "--port", "14503"],
            "127.0.0.2",
            14503,
            "http://127.0.0.2:14503",
            id="host-and-port",
        ),
        pytest.param(["--listen", "127.0.0.1:14504"], "127.0.0.1", 14504, "http://127.0.0.1:14504", id="listen-v4"),
        pytest.param(["--listen=127.0.0.2:14505"], "127.0.0.2", 14505, "http://127.0.0.2:14505", id="listen-equals"),
        pytest.param(["--listen", "[::1]:14506"], "::1", 14506, "http://[::1]:14506", id="listen-ipv6"),
        pytest.param(["--listen=[::1%0]:14506"], "::1", 14506, "http://[::1]:14506", id="listen-ipv6-loopback-scoped"),
        pytest.param(["--listen", "*:14507"], "localhost", 14507, "http://localhost:14507", id="listen-wildcard-star"),
        pytest.param(
            ["--listen", "0.0.0.0:14508"], "127.0.0.1", 14508, "http://127.0.0.1:14508", id="listen-wildcard-v4"
        ),
        pytest.param(["--listen", "[::]:14509"], "::1", 14509, "http://[::1]:14509", id="listen-wildcard-v6"),
        pytest.param(["--listen=[::0]:14509"], "::1", 14509, "http://[::1]:14509", id="listen-wildcard-v6-zero"),
        pytest.param(
            ["--host", "0:0:0:0:0:0:0:0", "--port", "14509"],
            "::1",
            14509,
            "http://[::1]:14509",
            id="host-wildcard-v6-expanded-with-port",
        ),
        pytest.param(["--listen", "127.0.0.1"], "127.0.0.1", 8080, "http://127.0.0.1:8080", id="listen-no-port-v4"),
        pytest.param(["--listen", "[::1]"], "::1", 8080, "http://[::1]:8080", id="listen-no-port-v6"),
        pytest.param(
            ["--listen", "127.0.0.1:14511 [::1]:14512"],
            "127.0.0.1",
            14511,
            "http://127.0.0.1:14511",
            id="listen-space-separated",
        ),
        pytest.param(
            ["--listen", "127.0.0.1:0 127.0.0.1:14511"],
            "127.0.0.1",
            14511,
            "http://127.0.0.1:14511",
            id="listen-skips-ephemeral-port-zero",
        ),
    ],
)
def test_start_args_explicit_port_and_listen(
    tmp_path: Path,
    start_args: list[str],
    expected_host: str,
    expected_port: int,
    expected_url: str,
) -> None:
    server = IndexServer(tmp_path, start_args=start_args)
    assert (server.host, server.port, server.url) == (expected_host, expected_port, expected_url)


@pytest.mark.parametrize(
    "make_args",
    [
        pytest.param(lambda port: ["--port", str(port)], id="port-space"),
        pytest.param(lambda port: [f"--port={port}"], id="port-equals"),
    ],
)
def test_create_server_start_args_port(tmp_path: Path, make_args: Callable[[int], list[str]]) -> None:
    port = _pick_free_port()
    with IndexServer(tmp_path, start_args=make_args(port)) as server:
        assert (server.port, server.url) == (port, f"http://localhost:{port}")
        response = get(f"{server.url}/+status", headers={"Accept": "application/json"})
        assert response.status_code == HTTPStatus.OK
        assert response.json()["result"]["port"] == port
        index = server.create_index("base")
        assert index.url == f"http://localhost:{port}/root/base/+simple/"


def _pick_free_port() -> int:
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind(("", 0))
        return int(sock.getsockname()[1])


@pytest.mark.parametrize(
    ("make_args", "expected_host"),
    [
        pytest.param(lambda port: ["--listen", f"127.0.0.1:{port}"], "127.0.0.1", id="listen-loopback"),
        pytest.param(lambda port: ["--listen", f"*:{port}"], "localhost", id="listen-wildcard"),
        pytest.param(
            lambda port: ["--listen", f"127.0.0.1:0 127.0.0.1:{port}"],
            "127.0.0.1",
            id="listen-ephemeral-and-concrete",
        ),
    ],
)
def test_create_server_start_args_listen(
    tmp_path: Path, make_args: Callable[[int], list[str]], expected_host: str
) -> None:
    port = _pick_free_port()
    with IndexServer(tmp_path, start_args=make_args(port)) as server:
        assert (server.host, server.port, server.url) == (expected_host, port, f"http://{expected_host}:{port}")
        response = get(f"{server.url}/+status", headers={"Accept": "application/json"})
        assert response.status_code == HTTPStatus.OK
        index = server.create_index("base")
        assert index.url == f"http://{expected_host}:{port}/root/base/+simple/"


def test_create_server_port_override_before_enter(tmp_path: Path) -> None:
    server = IndexServer(tmp_path)
    custom_port = _pick_free_port()
    server.port = custom_port
    with server:
        assert (server.port, server.url) == (custom_port, f"http://localhost:{custom_port}")
        response = get(f"{server.url}/+status", headers={"Accept": "application/json"})
        assert response.status_code == HTTPStatus.OK
        assert response.json()["result"]["port"] == custom_port
        index = server.create_index("base")
        assert index.url == f"http://localhost:{custom_port}/root/base/+simple/"


def test_create_server_start_args_wildcard_host(tmp_path: Path) -> None:
    with IndexServer(
        tmp_path,
        start_args=["--host", "0.0.0.0"],  # ruff:ignore[hardcoded-bind-all-interfaces]  # wildcard host under test
    ) as server:
        assert (server.host, server.url) == ("127.0.0.1", f"http://127.0.0.1:{server.port}")
        response = get(f"{server.url}/+status", headers={"Accept": "application/json"})
        assert response.status_code == HTTPStatus.OK
        assert response.json()["result"]["host"] == "0.0.0.0"  # ruff:ignore[hardcoded-bind-all-interfaces]  # expected status


def test_server_probes_all_ipv4_interfaces(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bound_addresses: list[socket._Address] = []

    class ProbeSocket(socket.socket):
        def bind(self, address: socket._Address) -> None:
            bound_addresses.append(address)
            super().bind(address)

    monkeypatch.setattr(socket, "socket", ProbeSocket)

    IndexServer(tmp_path)

    assert bound_addresses == [("", 0)]


def test_create_server_rejects_duplicate_index(tmp_path: Path) -> None:
    with IndexServer(tmp_path) as server:
        server.create_index("base")
        with pytest.raises(ValueError, match="index base already exists"):
            server.create_index("base")


def test_create_server_rejects_missing_scripts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sysconfig, "get_path", lambda _name: None)

    with pytest.raises(RuntimeError, match="could not get scripts folder of host interpreter"):
        IndexServer(tmp_path)


def test_create_server_reports_missing_executable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sysconfig, "get_path", lambda _name: str(tmp_path / "missing"))

    with ExitStack() as stack, pytest.raises(FileNotFoundError):
        stack.enter_context(IndexServer(tmp_path))


def test_create_server_reports_startup_failure(tmp_path: Path) -> None:
    with ExitStack() as stack, pytest.raises(RuntimeError, match="exited before it was ready"):
        stack.enter_context(IndexServer(tmp_path, start_args=["--definitely-invalid"]))


@pytest.mark.parametrize(
    "start_args",
    [pytest.param([], id="normal-exit"), pytest.param(["--definitely-invalid"], id="failed-start")],
)
def test_server_leaves_no_unclosed_pipe(tmp_path: Path, start_args: list[str]) -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ResourceWarning)
        with suppress(RuntimeError), IndexServer(tmp_path, start_args=start_args):
            pass
        gc.collect()

    assert [str(warning.message) for warning in caught if warning.category is ResourceWarning] == []
