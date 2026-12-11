"""The theme engine (plan rev 2): one validated theme model, built in pure stages keyed by content hash, behind gates that block publishing.

Release 1 serves v1's renderers from the engine's model (compat.py) for themes whose THEME_ENGINE flag is "v2data" (serve.py); the default
everywhere is "v1", under which nothing here runs on a request. Stages:
  A universe/ (membership, builder A) -> B figures/ -> C model/ -> H gates/ ; compat.py and serve.py connect them to the v1 routes.
Contracts: contracts.py. Keys: hashing.py, versions.py, store.py."""
