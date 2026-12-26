"""Mouse chord and button ownership, independent of OS and Qt event queues."""
from threading import RLock


class RadialGesture:
    def __init__(self, notify):
        self.notify = notify
        self.lock = RLock()
        self.showing = False
        self.right = False
        self.left = False
        self.owned = set()
        self.dragging = False
        self.clicking = False
        self.origin = None
        self.session = 0

    def manual(self):
        with self.lock:
            self.session += 1
            self.showing = True
            self.dragging = self.clicking = False

    def close(self):
        with self.lock:
            self.showing = self.dragging = self.clicking = False
            self.origin = None
            # Keep ownership of any physical downs we consumed. Their ups
            # must not reach another application's buttons after cancellation.

    def feed(self, kind, x=0, y=0):
        with self.lock:
            if kind == 'escape':
                if self.showing:
                    self.close()
                    self.notify('cancel', x, y)
                    return True
            elif kind == 'move':
                if self.showing:
                    self.notify('move', x, y)
                elif self.origin and max(abs(x - self.origin[0]), abs(y - self.origin[1])) > 4:
                    self.origin = None  # An ordinary right-button drag.
            elif kind == 'rdown':
                self.right = True
                self.origin = None if self.left else (x, y)
                if self.showing:
                    self.owned.add('r')
                    self.close()
                    self.notify('cancel', x, y)
                    return True
            elif kind == 'ldown':
                self.left = True
                if self.showing:
                    self.clicking = True
                    self.owned.add('l')
                    return True
                if self.right and self.origin is not None:
                    self.owned.update(('l', 'r'))
                    self.session += 1
                    self.showing = self.dragging = True
                    self.notify('open', x, y)
                    return True
            elif kind in ('rup', 'lup'):
                button = kind[0]
                if button == 'r':
                    self.right = False
                    self.origin = None
                else:
                    self.left = False
                if button in self.owned:
                    self.owned.discard(button)
                    if self.dragging:
                        self.dragging = False
                        self.notify('release', x, y)
                    elif button == 'l' and self.clicking:
                        self.clicking = False
                        self.notify('click', x, y)
                    return True
            return False

    def disarm_right(self):
        """A platform forwarded a held right button to its original target."""
        with self.lock:
            self.origin = None
