"""The theme engine (plan rev 2): one validated theme model, built in pure stages keyed by content hash, behind gates that block publishing.

rm199: the engine serves every theme (serve.py: its dive, web page, deck and guide; v1's deck and guide are gone); the theme's checked map
and dive, which membership is built from, stay in app/intel. Stages:
  A universe/ (membership, builder A) -> B figures/ -> C model/ -> H gates/ ; compat.py and serve.py connect them to the theme routes.
Contracts: contracts.py. Keys: hashing.py, versions.py, store.py."""
