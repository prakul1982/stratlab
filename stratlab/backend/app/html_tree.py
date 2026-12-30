"""An HTML page read into a tree, let go at once after use (mem253).

Every node of a BeautifulSoup tree points at its parent, its neighbours and the next one, so nothing of a page read is freed when its reader is
done: it waits for a whole collection, and one set aside meanwhile (memguard.collect) stays until the next whole pass. A 100 KB page is 10 to
20 MB of nodes. `tree` takes the tree apart as its reader ends, whatever the reader raised."""
import contextlib


def let_go(soup) -> None:
    try:
        for part in list(soup.contents):         # (the tree's own decompose stops at itself: its first part isn't linked from it)
            part.decompose()
        soup.decompose()
    except Exception:                    # a tree half read: the collector has it, as before
        pass


@contextlib.contextmanager
def tree(html: str):
    """The page's tree, for the length of the block: take texts out of it (str), never a node."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    try:
        yield soup
    finally:
        let_go(soup)
