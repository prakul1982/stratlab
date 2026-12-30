"""rm199: the theme engine's version and file stood in for route tests (the engine's own tests build and draw them; the fake world has no
engine store). The dive served is marked as an engine version, and its file is a small PDF or PowerPoint stand-in, given the last check's slip (ov252), so a route's own rules
(the AI map's 202, counting, keeping and the plan's limits) run as they do in production."""


def engine_files(monkeypatch, file_for=None):
    from app import engine_door
    from app.intel import theme_routes as T
    from app.theme_engine import files
    monkeypatch.setattr(T, "engine_dive", lambda r, theme, m, dive, profile=None: {**dive, "engine_key": "model:standin",
                                                                                  "engine_served": "new", "engine_grade": "A"})
    monkeypatch.setattr(files, "file_for", file_for or (lambda kind, fmt, *a, **k: engine_door.checked((b"%PDF-engine " + kind.encode()) if fmt == "pdf"
                                                         else (b"PK-engine " + kind.encode()))))
