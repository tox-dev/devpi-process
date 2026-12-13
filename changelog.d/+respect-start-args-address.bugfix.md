Respect `--host`, `--port`, and `--listen` options passed in `IndexServer(..., start_args=...)` when starting
`devpi-server` and building `host`, `port`, and `url`, omitting the default `--port` flag when overridden and formatting
IPv6 hosts in brackets.
