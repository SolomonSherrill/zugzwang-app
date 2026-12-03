"""The sidecar's features, one module each (CLEAN-1 C). Each owns its RPC methods (a mixin of sidecar/main.py's
Server) and the runners and helpers only it uses: a run that adds or changes a feature changes its own file.
`common` holds what they all share (the protocol's writers, the clock), `engine` the engines' shared pieces."""
