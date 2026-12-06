"""Pre-navigation guard for the privileged shell, not for external browser tabs.

Install on the owning GUI thread before loading any page or exposing the API.
The caller must revoke authority and dispose the control on abort. No runtime
wiring is provided here: the bootstrap and bridge need independent review.
"""
from urllib.parse import urlsplit


def _local_origin(uri):
    if not isinstance(uri, str) or not uri or len(uri) > 8192:
        return None
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in uri) or '\\' in uri:
        return None
    try:
        u = urlsplit(uri)
        if u.scheme != 'http' or u.hostname not in ('127.0.0.1', 'localhost'):
            return None
        port = u.port
        if port is None or not 1024 <= port <= 65535:
            return None
        if u.netloc != f'{u.hostname}:{port}':
            return None
        return u.scheme, u.hostname, port
    except (ValueError, TypeError):
        return None


class ShellOriginGuard:
    def __init__(self, expected_url, abort):
        self.origin = _local_origin(expected_url)
        if self.origin is None:
            raise ValueError('Expected an explicit local shell origin')
        u = urlsplit(expected_url)
        if u.path not in ('', '/') or u.query or u.fragment:
            raise ValueError('Expected a local shell root')
        if not callable(abort):
            raise TypeError('Abort callback required')
        self._abort = abort
        self._started = False
        self._failed = False
        self._installed = False

    @property
    def failed(self):
        return self._failed

    def allows(self, uri):
        return not self._failed and _local_origin(uri) == self.origin

    def _trip(self, reason):
        if not self._failed:
            self._failed = True
            self._abort(reason)

    def install(self, core):
        """Caller guarantees a blank, unprivileged core and no competing handler.

        Partial installation is not usable. Abort must close the privileged host;
        never continue with a partly configured guard or an already loaded page.
        """
        try:
            if self._failed or self._installed or str(core.Source) not in ('', 'about:blank'):
                raise RuntimeError('Guard requires a fresh blank control')

            def navigation(_, args):
                try:
                    allowed = self.allows(str(args.Uri))
                except Exception:
                    allowed = False
                if not allowed:
                    args.Cancel = True
                elif not args.Cancel:
                    self._started = True

            def frame(_, args):
                # No child documents in the privileged shell contract.
                args.Cancel = True

            def popup(_, args):
                args.Handled = True

            def external(_, args):
                args.Cancel = True

            def source_changed(_, args):
                try:
                    source = str(core.Source)
                    valid = self.allows(source) or (not self._started and
                        not self._failed and source in ('', 'about:blank'))
                except Exception:
                    valid = False
                if not valid:
                    self._trip('SHELL_SOURCE_CHANGED')

            core.NavigationStarting += navigation
            core.FrameNavigationStarting += frame
            core.NewWindowRequested += popup
            core.LaunchingExternalUriScheme += external
            core.SourceChanged += source_changed
            self._installed = True
        except Exception:
            self._trip('SHELL_GUARD_INSTALL_FAILED')
            raise
        return self
