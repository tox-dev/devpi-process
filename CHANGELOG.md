# Changelog

<!-- towncrier release notes start -->

<a name="release-1-4-1"></a>

## 1.4.1 (2026-12-15)

<a name="release-1-4-1-packaging"></a>

### Packaging

- Distribution packagers can set `PYTHON_SBOM_DISABLE=1` to build wheels without installing `python-sbom`
  ([#346](https://github.com/tox-dev/devpi-process/pull/346)) by [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-4-0"></a>

## 1.4.0 (2026-12-14)

<a name="release-1-4-0-added"></a>

### Added

- Use the address from `--host`, `--port` or `--listen` in `IndexServer(..., start_args=...)` for client connections and
  index URLs ([#344](https://github.com/tox-dev/devpi-process/pull/344)) by
  [@cosmoh8sgrass](https://github.com/cosmoh8sgrass) and [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-3-5"></a>

## 1.3.5 (2026-12-06)

<a name="release-1-3-5-fixed"></a>

### Fixed

- Close the devpi server output pipe and wait for the server process when `IndexServer` stops, so leaving the context
  manager no longer leaves an unclosed file behind for a `ResourceWarning`
  ([#340](https://github.com/tox-dev/devpi-process/pull/340)) by [@vinilpolepalli](https://github.com/vinilpolepalli)
  and [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-3-5-performance"></a>

### Performance

- Defer server helper imports on Python 3.15 until a server needs them
  ([#330](https://github.com/tox-dev/devpi-process/pull/330)) by [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-3-4"></a>

## 1.3.4 (2026-11-18)

<a name="release-1-3-4-fixed"></a>

### Fixed

- Report an error when devpi exits before it is ready, and clean up the child process if startup fails
  ([#319](https://github.com/tox-dev/devpi-process/pull/319)) by [@gaborbernat](https://github.com/gaborbernat).
- Restore `Index` and `IndexServer` definitions to `devpi_process` so their classes and methods retain their original
  module and source paths ([#321](https://github.com/tox-dev/devpi-process/pull/321)) by
  [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-3-4-packaging"></a>

### Packaging

- Every wheel now carries a [PEP 770](https://peps.python.org/pep-0770/) CycloneDX SBOM in its `.dist-info/sboms`
  directory, written at build time by [python-sbom](https://github.com/tox-dev/python-sbom)
  ([#317](https://github.com/tox-dev/devpi-process/pull/317)) by [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-3-3"></a>

## 1.3.3 (2026-11-04)

<a name="release-1-3-2"></a>

## 1.3.2 (2026-10-27)

<a name="release-1-3-2-fixed"></a>

### Fixed

- Fix repository links in the PyPI project description ([#292](https://github.com/tox-dev/devpi-process/pull/292)) by
  [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-3-1"></a>

## 1.3.1 (2026-10-19)

<a name="release-1-3-1-documentation"></a> <a name="release-1-3-1-packaging"></a>

### Packaging

- Publish a GitHub Release with the tagged changelog after each PyPI upload
  ([#290](https://github.com/tox-dev/devpi-process/pull/290)) by [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-3-0"></a>

## 1.3.0 (2026-10-10)

<a name="release-1-3-0-changes"></a> <a name="release-1-3-0-added"></a>

### Added

- Require Python 3.11 ([#284](https://github.com/tox-dev/devpi-process/pull/284)) by
  [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-2-0"></a>

## 1.2.0 (2026-07-21)

<a name="release-1-2-0-other-changes"></a> <a name="release-1-2-0-added"></a>

### Added

- Add Python 3.15 support ([#262](https://github.com/tox-dev/devpi-process/pull/262)) by
  [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-1-1"></a>

## 1.1.1 (2026-02-23)

<a name="release-1-1-0"></a>

## 1.1.0 (2025-10-09)

<a name="release-1-1-0-added"></a>

### Added

- Add Python 3.14 support and end support for Python 3.8 and 3.9
  ([#196](https://github.com/tox-dev/devpi-process/pull/196)) by [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-0-2"></a>

## 1.0.2 (2024-09-18)

<a name="release-1-0-1"></a>

## 1.0.1 (2024-09-08)

<a name="release-1-0-1-added"></a>

### Added

- Declare Python 3.13 support ([#130](https://github.com/tox-dev/devpi-process/pull/130)) by
  [@gaborbernat](https://github.com/gaborbernat).

<a name="release-1-0-0"></a>

## 1.0.0 (2023-08-22)

<a name="release-0-3-1"></a>

## 0.3.1 (2023-06-15)

<a name="release-0-3-0"></a>

## 0.3.0 (2022-12-03)

<a name="release-0-3-0-changes"></a> <a name="release-0-3-0-added"></a>

### Added

- Declare Python 3.11 support ([#31](https://github.com/tox-dev/devpi-process/pull/31)) by
  [@gaborbernat](https://github.com/gaborbernat).

<a name="release-0-3-0-fixed"></a>

### Fixed

- Show stdout/stderr details if a command fails by [@gaborbernat](https://github.com/gaborbernat).

<a name="release-0-2"></a>

## 0.2 (2021-12-29)

<a name="release-0-2-other-changes"></a> <a name="release-0-2-added"></a>

### Added

- Drop Python 3.6 support by [@gaborbernat](https://github.com/gaborbernat).

<a name="release-0-2-fixed"></a>

### Fixed

- Index URL now ends with `/` to avoid redirect when sending a GET by [@gaborbernat](https://github.com/gaborbernat).

<a name="release-0-1"></a>

## 0.1 (2021-06-17)

<a name="release-0-1-added"></a>

### Added

- First release by [@gaborbernat](https://github.com/gaborbernat).
