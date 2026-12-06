Close the devpi server output pipe and wait for the server process when `IndexServer` stops, so leaving the context
manager no longer leaves an unclosed file behind for a `ResourceWarning`.
