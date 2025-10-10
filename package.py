import sublime
import sublime_plugin
import re
import json
import typing as t


SETTINGS_KEY = 'pfs'
STATUS_KEY = 'pfs'

TRUE_TOKENS = {'true', 'on', 'yes'}
FALSE_TOKENS = {'false', 'off', 'no'}

PANEL_NAME = 'pfs_overrides'
DEFAULT_TAB_SIZE = 2

RE_KV = re.compile(r'(?:lsp|editor)\.[A-Za-z0-9._]+\s*=\s*.+', re.MULTILINE)


def current_overrides(view: sublime.View) -> t.Dict[str, t.Any]:
    current = view.settings().get(SETTINGS_KEY, {})
    return current if isinstance(current, dict) else {}


def apply_overrides(view: sublime.View, overrides: t.Dict[str, t.Any]):
    prev_keys = set(current_overrides(view))
    next_keys = set(overrides)

    s = view.settings()
    for k in prev_keys - next_keys:
        s.erase(k)
    for k, v in overrides.items():
        s.set(k, v)

    if overrides:
        s.set(SETTINGS_KEY, overrides)
        view.set_status(STATUS_KEY, f'Per-File Settings: {len(overrides)} overrides')
    else:
        s.erase(SETTINGS_KEY)
        view.erase_status(STATUS_KEY)


def clear_overrides(view: sublime.View):
    apply_overrides(view, {})


def first_comment_block(view: sublime.View) -> t.Optional[sublime.Region]:
    r = view.find(r'\S', sublime.Region(0, 1).begin())
    if not r:
        return None

    is_comment = view.match_selector(r.begin(), 'comment')
    if not is_comment:
        return None

    regions = sorted(view.find_by_selector('comment'), key=lambda r: (r.begin(), r.end()))
    if not regions:
        return None

    regions = iter(regions)
    merged = next(regions)
    pattern = re.compile(r'\s*')

    for r in regions:
        gap = sublime.Region(merged.end(), r.begin())
        if gap.empty() or pattern.fullmatch(view.substr(gap) or ''):
            merged = sublime.Region(merged.begin(), max(merged.end(), r.end()))
        else:
            break

    return merged


def parse_header(view: sublime.View) -> t.Dict[str, t.Any]:
    comment_block = first_comment_block(view)
    if not comment_block:
        return {}

    lines = view.substr(comment_block).splitlines()
    result: t.Dict[str, t.Any] = {}

    for line in lines:
        match = RE_KV.search(line)
        if match:
            k, v = match.group(0).split('=', 1)
            k, v = k.strip().lower(), v.strip()
            result[k] = v

    return result


def to_bool(v: t.Any) -> bool:
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in TRUE_TOKENS:
        return True
    if s in FALSE_TOKENS:
        return False
    raise ValueError(f'Cannot convert to bool: {v!r}')


class PfsListener(sublime_plugin.EventListener):
    def on_load(self, view: sublime.View): self.apply(view)
    def on_post_save(self, view: sublime.View): self.apply(view)
    def on_activated(self, view: sublime.View): self.apply(view)

    def apply(self, view: sublime.View):
        kvs = parse_header(view)
        if not kvs:
            clear_overrides(view)
            return

        overrides: t.Dict[str, t.Any] = {}
        for k, v in kvs.items():
            try:
                # editor.*
                if k == 'editor.font_face':
                    overrides['font_face'] = v
                if k == 'editor.font_size':
                    overrides['font_size'] = int(v)

                # lsp.*
                if k == 'lsp.format':
                    overrides['lsp_format_on_save'] = to_bool(v)
                if k == 'lsp.organize_imports':
                    overrides['lsp_code_actions_on_save'] = { 'source.organizeImports': to_bool(v) }
            except Exception:
                continue

        apply_overrides(view, overrides)

        
class PfsShowOverridesCommand(sublime_plugin.WindowCommand):
    def run(self):
        view = self.window.active_view()
        if not view:
            return

        panel = self.window.create_output_panel(PANEL_NAME)
        panel.assign_syntax('Packages/JSON/JSON.sublime-syntax')

        panel.set_read_only(False)
        panel.run_command('select_all')
        panel.run_command('right_delete')
        
        tab_size = panel.settings().get('tab_size')
        if not isinstance(tab_size, int):
            tab_size = DEFAULT_TAB_SIZE

        overrides = current_overrides(view)
        if not overrides:
            panel.run_command('append', { 'characters': 'no overrides for this file' })
        else:
            panel.run_command('append', { 'characters': json.dumps(current_overrides(view), indent=tab_size) })

        panel.set_read_only(True)
        self.window.run_command('show_panel', { 'panel': 'output.' + PANEL_NAME })
