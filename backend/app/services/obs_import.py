"""Turn OBS's scene list into deck pages, in one go.

The first import creates a "Scènes OBS" page. Running it again adds only what
is new: tiles you renamed, moved or re-iconed stay as they are, and nothing is
ever deleted. Scenes that left OBS are reported so they can be cleaned up.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlmodel import Session, select

from ..models import (
    GRID_COLS,
    GRID_ROWS,
    MAX_COLS,
    MAX_ROWS,
    Action,
    ActionType,
    Category,
    Page,
    Tile,
)

PAGE_NAME = "Scènes OBS"
# Marks the tiles made here, so a renamed page is still recognised next time.
SOURCE = "obs-import"

# First match wins; checked against the lowercased scene name.
_ICONS: list[tuple[tuple[str, ...], str]] = [
    (("pause", "brb", "afk", "reviens", "break"), "coffee"),
    (("début", "debut", "start", "intro", "bientôt", "bientot", "soon", "attente"), "hourglass-medium"),
    (("fin", "end", "outro", "bye", "merci"), "flag-checkered"),
    (("discussion", "chat", "talk", "blabla"), "chat-circle-dots"),
    (("cam", "caméra", "camera", "webcam", "face"), "video-camera"),
    (("jeu", "game", "gaming", "play"), "game-controller"),
    (("écran", "ecran", "screen", "desktop", "bureau", "display"), "monitor"),
    (("musique", "music", "dj"), "music-notes"),
    (("invité", "invite", "guest", "interview", "duo", "collab"), "users-three"),
]


def icon_for(scene: str) -> str:
    name = scene.lower()
    words = name.replace("-", " ").replace("_", " ").split()
    for keywords, icon in _ICONS:
        for keyword in keywords:
            # Short words match whole, or "end" would claim "Weekend".
            if keyword in words or (len(keyword) > 3 and keyword in name):
                return icon
    return "monitor-play"


def grid_for(count: int) -> tuple[int, int]:
    """Smallest allowed grid that holds ``count`` tiles."""
    sizes = [
        (rows, cols)
        for rows in range(GRID_ROWS, MAX_ROWS + 1)
        for cols in range(GRID_COLS, MAX_COLS + 1)
    ]
    for rows, cols in sorted(sizes, key=lambda s: (s[0] * s[1], s[0])):
        if rows * cols >= count:
            return rows, cols
    return MAX_ROWS, MAX_COLS


def _scene_of(action: Optional[Action]) -> Optional[str]:
    if action is None or action.type != ActionType.obs:
        return None
    params = action.params or {}
    if params.get("request") != "SetCurrentProgramScene":
        return None
    return (params.get("args") or {}).get("sceneName")


def _category(session: Session) -> Category:
    category = (
        session.exec(select(Category).where(Category.color == "stream")).first()
        or session.exec(select(Category)).first()
    )
    if category is None:
        category = Category(name="Stream", color="stream", icon="broadcast")
        session.add(category)
        session.flush()
    return category


def import_scenes(session: Session, profile_id: str, scenes: list[str]) -> dict[str, Any]:
    """Create or complete the scene pages of a profile. Caller has checked it exists."""
    pages = session.exec(
        select(Page).where(Page.profile_id == profile_id).order_by(Page.position)
    ).all()

    targets: list[Page] = []
    taken: dict[str, dict[tuple[int, int], Tile]] = {}
    present: dict[str, str] = {}  # scene -> label shown on its tile
    for page in pages:
        tiles = session.exec(select(Tile).where(Tile.page_id == page.id)).all()
        imported = False
        found: dict[str, str] = {}
        for tile in tiles:
            action = session.get(Action, tile.action_id) if tile.action_id else None
            scene = _scene_of(action)
            if scene is None or action is None:
                continue
            found[scene] = tile.custom_label or action.label
            imported = imported or (action.params or {}).get("source") == SOURCE
        if imported:
            targets.append(page)
            taken[page.id] = {(t.row, t.col): t for t in tiles}
            present.update(found)

    missing = [name for name in scenes if name not in present]
    stale = [label for scene, label in present.items() if scene not in scenes]
    category = _category(session)
    new_pages: list[str] = []
    new_tiles: list[str] = []
    touched: set[str] = set()
    queue = list(missing)

    def fill(page: Page) -> None:
        used = taken.setdefault(page.id, {})
        for row in range(page.rows):
            for col in range(page.cols):
                if not queue:
                    return
                slot = used.get((row, col))
                if slot is not None and slot.action_id is not None:
                    continue
                scene = queue.pop(0)
                action = Action(
                    category_id=category.id,
                    label=scene,
                    icon=icon_for(scene),
                    type=ActionType.obs,
                    params={
                        "request": "SetCurrentProgramScene",
                        "args": {"sceneName": scene},
                        "source": SOURCE,
                    },
                    template=False,
                )
                session.add(action)
                session.flush()
                tile = slot or Tile(page_id=page.id, row=row, col=col)
                tile.action_id = action.id
                session.add(tile)
                session.flush()
                used[(row, col)] = tile
                new_tiles.append(tile.id)
                touched.add(page.id)

    for page in targets:
        fill(page)
    if queue and targets:
        # Grow the last page before opening another one.
        last = targets[-1]
        rows, cols = grid_for(len(taken[last.id]) + len(queue))
        last.rows, last.cols = max(last.rows, rows), max(last.cols, cols)
        session.add(last)
        touched.add(last.id)
        fill(last)
    while queue:
        rows, cols = grid_for(len(queue))
        number = len(targets) + 1
        page = Page(
            profile_id=profile_id,
            name=PAGE_NAME if number == 1 else f"{PAGE_NAME} {number}",
            color="stream",
            icon="film-slate",
            position=len(pages) + len(new_pages),
            rows=rows,
            cols=cols,
        )
        session.add(page)
        session.flush()
        targets.append(page)
        new_pages.append(page.id)
        fill(page)

    session.commit()
    return {
        "page_id": targets[0].id if targets else None,
        "added": missing,
        "stale": stale,
        "total": len(scenes),
        "new_pages": new_pages,
        "new_tiles": new_tiles,
        "touched": sorted(touched),
    }
